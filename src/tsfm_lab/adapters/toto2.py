"""Toto2 adapter.

Input mode:
    X[T,F] -> target[1,F,T] native multivariate tensor.

Output:
    Toto2 quantiles[9,1,F,H]
    -> ForecastResult(point[H,F], quantiles[Q,H,F]).

Important:
    This adapter is a learned native-multivariate TSFM route: it preserves the
    full `X[T,F]` matrix as one model input, unlike feature-as-item adapters.
    The point forecast is q0.5 median, not a separate statistical mean.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from tsfm_lab.adapters._common import build_adapter_result, prepare_forecast_input
from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)


DEFAULT_TOTO2_MODEL_ID = "Datadog/Toto-2.0-4m"
TOTO2_CONTEXT_PATCH_SIZE = 32

TOTO2_SOURCE_QUANTILES = [
    0.1,
    0.2,
    0.3,
    0.4,
    0.5,
    0.6,
    0.7,
    0.8,
    0.9,
]


def _lazy_import_toto2() -> tuple[Any, Any]:
    try:
        import torch
        from toto2 import Toto2Model
    except ImportError as exc:
        raise ImportError(
            "Toto2 backend requires `toto-2`. Install it in a dedicated "
            "backend environment with:\n\n"
            '    pip install "toto-2 @ git+https://github.com/DataDog/toto.git'
            '#subdirectory=toto2"\n'
        ) from exc

    return torch, Toto2Model


def _resolve_device(device: str, torch: Any) -> str:
    if device == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"

    if device not in {"cpu", "cuda"}:
        raise ValueError("device must be one of {'auto', 'cpu', 'cuda'}.")

    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("device='cuda' was requested, but CUDA is not available.")

    return device


def _resolve_dtype(dtype: str, torch: Any) -> Any:
    if dtype == "float32":
        return torch.float32
    if dtype == "bfloat16":
        return torch.bfloat16
    if dtype == "float16":
        return torch.float16

    raise ValueError("dtype must be one of {'float32', 'bfloat16', 'float16'}.")


def _validate_toto2_requested_quantiles(quantiles: list[float]) -> None:
    supported = set(TOTO2_SOURCE_QUANTILES)
    unsupported = [q for q in quantiles if q not in supported]

    if unsupported:
        raise ValueError(
            "Toto2 adapter only supports source quantiles "
            f"{TOTO2_SOURCE_QUANTILES}. Unsupported requested quantiles: {unsupported}."
        )


def _normalize_toto2_knots(knots: Any) -> list[float]:
    """Convert tensor/list knot values into comparable rounded float keys."""

    if hasattr(knots, "detach"):
        knots = knots.detach().cpu().float().numpy().tolist()

    return [round(float(x), 6) for x in knots]


def _validate_toto2_model_quantiles(model: Any) -> None:
    """Guard against silently mis-mapping Toto2 output channels to quantiles."""

    knots = getattr(getattr(model, "output_head", None), "knots", None)

    if knots is None:
        raise RuntimeError(
            "Toto2 model has no output_head.knots; cannot map quantile channels safely."
        )

    observed = _normalize_toto2_knots(knots)
    expected = _normalize_toto2_knots(TOTO2_SOURCE_QUANTILES)

    if observed != expected:
        raise RuntimeError(
            f"Toto2 output_head.knots={observed} does not match expected {expected}."
        )


def _align_context_to_patch_multiple(
    X: np.ndarray,
    *,
    patch_size: int = TOTO2_CONTEXT_PATCH_SIZE,
    policy: str = "strict",
) -> tuple[np.ndarray, int, int]:
    """Apply an explicit patch-alignment policy to the Toto2 context."""

    if patch_size <= 0:
        raise ValueError(f"patch_size must be positive, got {patch_size}.")

    if policy not in {"strict", "trim_left"}:
        raise ValueError("context_alignment_policy must be 'strict' or 'trim_left'.")

    context_len = X.shape[0]
    if context_len < patch_size:
        raise ValueError(
            f"Toto2 requires at least one full context patch of length {patch_size}; "
            f"got L={context_len}."
        )

    remainder = context_len % patch_size
    if remainder == 0:
        return X, context_len, 0

    if policy == "strict":
        raise ValueError(
            f"Toto2 context length L={context_len} is not divisible by patch_size={patch_size}. "
            "Pass context_alignment_policy='trim_left' to explicitly discard leading rows."
        )

    usable_len = context_len - remainder
    return X[-usable_len:], usable_len, remainder


def _validate_verified_dtype(dtype: str) -> None:
    """Reject low-precision modes until a real checkpoint smoke verifies them."""

    if dtype != "float32":
        raise NotImplementedError(
            f"Toto2 dtype={dtype!r} is not runtime-verified by this harness. "
            "Only float32 is currently supported; verify a real checkpoint before enabling "
            "float16 or bfloat16."
        )


def _toto2_quantiles_to_arrays(
    *,
    raw_quantiles: np.ndarray,
    requested_quantiles: list[float],
    pred_len: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Convert Toto2 raw quantiles into the project ForecastResult arrays."""

    raw = np.asarray(raw_quantiles, dtype=np.float32)

    if raw.ndim != 4:
        raise ValueError(f"Toto2 raw quantiles must be 4D [9,1,F,H], got shape {raw.shape}.")

    if raw.shape[0] != len(TOTO2_SOURCE_QUANTILES):
        raise ValueError(
            f"Toto2 source quantile dimension must be {len(TOTO2_SOURCE_QUANTILES)}, "
            f"got {raw.shape[0]}."
        )

    if raw.shape[1] != 1:
        raise ValueError(f"Toto2 adapter only supports batch size 1, got {raw.shape[1]}.")

    if raw.shape[3] < pred_len:
        raise ValueError(
            f"Toto2 raw horizon {raw.shape[3]} is shorter than pred_len={pred_len}."
        )

    _validate_toto2_requested_quantiles(requested_quantiles)

    source_index = {q: i for i, q in enumerate(TOTO2_SOURCE_QUANTILES)}

    # Toto2 exposes quantile channels only; use q0.5 as the canonical point.
    median_idx = source_index[0.5]
    point = raw[median_idx, 0, :, :pred_len].T

    quantile_blocks = []
    for q in requested_quantiles:
        idx = source_index[q]
        quantile_blocks.append(raw[idx, 0, :, :pred_len].T)

    quantile_array = np.stack(quantile_blocks, axis=0)

    if not np.isfinite(point).all():
        raise ValueError("Toto2 point output contains NaN or Inf.")

    if not np.isfinite(quantile_array).all():
        raise ValueError("Toto2 quantile output contains NaN or Inf.")

    return point.astype(np.float32), quantile_array.astype(np.float32)


class Toto2Forecaster(BaseZeroShotForecaster):
    """Zero-shot Toto2 forecaster using native multivariate input."""

    model_name = "toto2"

    def __init__(
        self,
        model_id: str = DEFAULT_TOTO2_MODEL_ID,
        device: str = "auto",
        dtype: str = "float32",
        decode_block_size: int | None = None,
        context_alignment_policy: str = "strict",
    ) -> None:
        self.model_id = model_id
        self.device = device
        self.dtype = dtype
        self.decode_block_size = decode_block_size
        if context_alignment_policy not in {"strict", "trim_left"}:
            raise ValueError("context_alignment_policy must be 'strict' or 'trim_left'.")
        self.context_alignment_policy = context_alignment_policy
        self._torch = None
        self._model = None
        self._device = None
        self._torch_dtype = None

    def load(self):
        """Load and cache the Toto2 model after validating its quantile knots."""

        if self._model is None:
            _validate_verified_dtype(self.dtype)
            torch, Toto2Model = _lazy_import_toto2()
            device = _resolve_device(self.device, torch)
            torch_dtype = _resolve_dtype(self.dtype, torch)
            model = Toto2Model.from_pretrained(self.model_id, map_location=device)
            model = model.to(device).eval()
            _validate_toto2_model_quantiles(model)

            self._torch = torch
            self._model = model
            self._device = device
            self._torch_dtype = torch_dtype
        return self

    def unload(self) -> None:
        """Release cached Toto2 model/device references."""

        self._torch = None
        self._model = None
        self._device = None
        self._torch_dtype = None

    def forecast(
        self,
        X: Any,
        quantiles: list[float],
        pred_len: int,
    ):
        """Run Toto2 native multivariate forecasting on a patch-aligned context."""

        prepared = prepare_forecast_input(
            X=X,
            quantiles=quantiles,
            pred_len=pred_len,
        )

        _validate_toto2_requested_quantiles(prepared.quantiles)

        self.load()
        torch = self._torch
        model = self._model
        device = self._device
        torch_dtype = self._torch_dtype

        patch_size = int(getattr(model.config, "patch_size", TOTO2_CONTEXT_PATCH_SIZE))
        context_X, effective_context_len, dropped_context_rows = (
            _align_context_to_patch_multiple(
                prepared.X,
                patch_size=patch_size,
                policy=self.context_alignment_policy,
            )
        )

        # Toto2 expects batch-major native multivariate input ``[B, F, T]``.
        # The harness forecasts one multivariate item at a time, hence B=1.
        target = torch.as_tensor(
            context_X.T,
            dtype=torch_dtype,
            device=device,
        ).unsqueeze(0)

        target_mask = torch.ones_like(target, dtype=torch.bool)
        series_ids = torch.zeros((1, prepared.X.shape[1]), dtype=torch.long, device=device)

        with torch.no_grad():
            raw_quantiles = model.forecast(
                {
                    "target": target,
                    "target_mask": target_mask,
                    "series_ids": series_ids,
                },
                horizon=prepared.pred_len,
                decode_block_size=self.decode_block_size,
                has_missing_values=False,
            )

        raw_np = raw_quantiles.detach().cpu().float().numpy()

        point, quantile_array = _toto2_quantiles_to_arrays(
            raw_quantiles=raw_np,
            requested_quantiles=prepared.quantiles,
            pred_len=prepared.pred_len,
        )

        return build_adapter_result(
            point=point,
            quantiles=quantile_array,
            quantile_levels=prepared.quantiles,
            model_name=self.model_name,
            feature_names=prepared.feature_names,
            point_kind=PointKind.Q0_5_MEDIAN,
            semantics=ForecastSemantics(
                input_layout=InputLayout.JOINT_MATRIX,
                cross_feature_semantics=CrossFeatureSemantics.LEARNED_JOINT,
                uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
                uses_future_covariates=False,
            ),
            backend="toto2",
            model_id=self.model_id,
            input_contract="X[T,F] -> target[1,F,T]",
            model_family="toto2",
            current_adapter_variant="joint_tensor_native_quantiles",
            device=device,
            dtype=self.dtype,
            decode_block_size=self.decode_block_size,
            has_missing_values=False,
            source_quantiles=TOTO2_SOURCE_QUANTILES,
            context_patch_size=patch_size,
            original_context_len=prepared.X.shape[0],
            effective_context_len=effective_context_len,
            dropped_context_rows=dropped_context_rows,
            context_alignment_policy=self.context_alignment_policy,
            raw_output_shape=list(raw_np.shape),
        )
