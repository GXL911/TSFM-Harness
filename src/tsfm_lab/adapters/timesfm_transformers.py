"""TimesFM 2.5 Transformers adapter.

Input mode:
    X[T,F] -> F univariate TimesFM `past_values` series.

Output:
    TimesFM mean/full predictions
    -> ForecastResult(point[H,F], quantiles[Q,H,F]).

Important:
    This adapter requires TimesFm2_5ModelForPrediction and rejects wrong model
    classes or incomplete checkpoint loading.
"""

from __future__ import annotations

import numpy as np

from tsfm_lab.adapters._common import build_adapter_result, prepare_forecast_input
from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)


DEFAULT_TIMESFM_QUANTILES = [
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


def _normalize_quantiles(quantiles: list[float]) -> list[float]:
    """Normalize quantile keys before exact membership checks."""

    return sorted(float(q) for q in quantiles)


def _validate_timesfm_quantiles(
    requested_quantiles: list[float],
    source_quantiles: list[float] | None = None,
) -> list[float]:
    requested = _normalize_quantiles(requested_quantiles)
    source = _normalize_quantiles(source_quantiles or DEFAULT_TIMESFM_QUANTILES)

    unsupported = [q for q in requested if q not in source]

    if unsupported:
        raise ValueError(
            "TimesFM adapter only supports quantiles exposed by the model config. "
            f"Supported quantiles: {source}. "
            f"Unsupported requested quantiles: {unsupported}."
        )

    return requested


def _convert_timesfm_outputs_to_result(
    *,
    mean_predictions,
    full_predictions,
    requested_quantiles: list[float],
    source_quantiles: list[float],
    pred_len: int,
    feature_names: list[str],
    model_name: str,
    model_id: str,
) -> ForecastResult:
    """
    Convert TimesFM backend output into ForecastResult.

    Expected backend shapes:
        mean_predictions: [F, L]
        full_predictions: [F, L, C]

    Project output shapes:
        point: [H, F]
        quantiles: [Q, H, F]
    """
    mean_np = np.asarray(mean_predictions, dtype=np.float32)
    full_np = np.asarray(full_predictions, dtype=np.float32)

    if mean_np.ndim != 2:
        raise ValueError(f"mean_predictions must have shape [F, L], got {mean_np.shape}.")

    if full_np.ndim != 3:
        raise ValueError(f"full_predictions must have shape [F, L, C], got {full_np.shape}.")

    feature_count, returned_len = mean_np.shape

    if returned_len < pred_len:
        raise ValueError(
            f"TimesFM mean_predictions returned length L={returned_len}, "
            f"but pred_len={pred_len} was requested."
        )

    if full_np.shape[0] != feature_count:
        raise ValueError(
            f"full_predictions feature dimension {full_np.shape[0]} does not match "
            f"mean_predictions feature dimension {feature_count}."
        )

    if full_np.shape[1] < pred_len:
        raise ValueError(
            f"TimesFM full_predictions returned length L={full_np.shape[1]}, "
            f"but pred_len={pred_len} was requested."
        )

    if len(feature_names) != feature_count:
        raise ValueError(f"len(feature_names)={len(feature_names)} must match F={feature_count}.")

    source_quantiles = _normalize_quantiles(source_quantiles)
    requested_quantiles = _validate_timesfm_quantiles(requested_quantiles, source_quantiles)

    channel_count = full_np.shape[2]

    # Some TimesFM builds include a leading point/mean channel before the
    # quantile channels; others expose only quantile channels. Support both, but
    # fail on ambiguous channel counts instead of silently shifting quantiles.
    if channel_count == len(source_quantiles) + 1:
        quantile_block = full_np[:, :pred_len, 1:]
    elif channel_count == len(source_quantiles):
        quantile_block = full_np[:, :pred_len, :]
    else:
        raise ValueError(
            "Unexpected TimesFM full_predictions channel count. "
            f"Got C={channel_count}, expected {len(source_quantiles)} "
            f"or {len(source_quantiles) + 1}."
        )

    source_to_index = {q: i for i, q in enumerate(source_quantiles)}

    mean = mean_np[:, :pred_len].T.copy()

    q_arr = np.zeros((len(requested_quantiles), pred_len, feature_count), dtype=np.float32)

    for qi, q in enumerate(requested_quantiles):
        src_idx = source_to_index[q]
        q_arr[qi] = quantile_block[:, :, src_idx].T

    return build_adapter_result(
        point=mean,
        quantiles=q_arr,
        quantile_levels=requested_quantiles,
        model_name=model_name,
        feature_names=feature_names,
        point_kind=PointKind.BACKEND_MEAN,
        semantics=ForecastSemantics(
            input_layout=InputLayout.FEATURE_AS_ITEM,
            cross_feature_semantics=CrossFeatureSemantics.SHARED_MODEL_INDEPENDENT,
            uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
            uses_future_covariates=False,
        ),
        backend="transformers",
        model_id=model_id,
        input_contract="X[T,F] -> F univariate TimesFM series",
        model_family="timesfm2_5",
        current_adapter_variant="hf_transformers_univariate_list",
        pred_len=pred_len,
        requested_quantiles=requested_quantiles,
        quantile_policy="model_config_quantiles_only",
        source_quantiles=source_quantiles,
    )


class TimesFMTransformersForecaster(BaseZeroShotForecaster):
    """
    TimesFM 2.5 zero-shot adapter via Hugging Face Transformers.

    Public contract
    ---------------
    Input:
        X: [T, F]

    Internal representation:
        Each feature column becomes one univariate TimesFM input series.

    Output:
        ForecastResult
            point: [H, F]
            quantiles: [Q, H, F]
    """

    model_name = "timesfm"

    def __init__(
        self,
        model_id: str = "google/timesfm-2.5-200m-transformers",
        forecast_context_len: int | None = None,
        device: str = "auto",
        dtype: str = "float32",
    ) -> None:
        self.model_id = model_id
        self.forecast_context_len = forecast_context_len
        self.device = device
        self.dtype = dtype
        self._torch = None
        self._model = None
        self._device = None
        self._torch_dtype = None

    def load(self):
        """Load and cache the validated Hugging Face TimesFM 2.5 model."""

        if self._model is None:
            torch, model_cls = self._import_dependencies()
            torch_dtype = self._resolve_torch_dtype(torch)
            model, loading_info = model_cls.from_pretrained(
                self.model_id,
                output_loading_info=True,
            )
            self._validate_loaded_model(model, loading_info)

            device = self._resolve_device(torch)
            model = model.to(torch_dtype).to(device).eval()

            self._torch = torch
            self._model = model
            self._device = device
            self._torch_dtype = torch_dtype
        return self

    def unload(self) -> None:
        """Release cached model/device references."""

        self._torch = None
        self._model = None
        self._device = None
        self._torch_dtype = None

    def forecast(
        self,
        X,
        quantiles: list[float],
        pred_len: int,
    ) -> ForecastResult:
        """Forecast each feature as an independent TimesFM univariate series."""

        prepared = prepare_forecast_input(X, quantiles=quantiles, pred_len=pred_len)

        self.load()
        torch = self._torch
        model = self._model
        torch_dtype = self._torch_dtype
        device = self._device

        source_quantiles = [float(q) for q in model.config.quantiles]
        requested_quantiles = _validate_timesfm_quantiles(prepared.quantiles, source_quantiles)

        # TimesFM Transformers consumes a list of univariate tensors. Each
        # original feature is therefore evaluated independently, not as one
        # native multivariate sequence.
        past_values = [
            torch.tensor(prepared.X[:, j], dtype=torch_dtype, device=device)
            for j in range(prepared.X.shape[1])
        ]

        forward_kwargs = {
            "past_values": past_values,
            "return_dict": True,
        }

        if self.forecast_context_len is not None:
            forward_kwargs["forecast_context_len"] = self.forecast_context_len

        with torch.no_grad():
            outputs = model(**forward_kwargs)

        mean_predictions = outputs.mean_predictions.detach().cpu().float().numpy()
        full_predictions = outputs.full_predictions.detach().cpu().float().numpy()

        return _convert_timesfm_outputs_to_result(
            mean_predictions=mean_predictions,
            full_predictions=full_predictions,
            requested_quantiles=requested_quantiles,
            source_quantiles=source_quantiles,
            pred_len=prepared.pred_len,
            feature_names=prepared.feature_names,
            model_name=self.model_name,
            model_id=self.model_id,
        )

    @staticmethod
    def _import_dependencies():
        try:
            import torch
            from transformers import TimesFm2_5ModelForPrediction
        except ImportError as exc:
            raise ImportError(
                "TimesFM 2.5 adapter requires a Transformers build that exposes "
                "`TimesFm2_5ModelForPrediction`.\n\n"
                "Do not use `TimesFmModelForPrediction` as a fallback: it can "
                "instantiate a `timesfm2_5` checkpoint with the old `timesfm` class "
                "and randomly initialize many weights.\n"
                "Install optional dependencies with:\n\n"
                "    pip install -e '.[timesfm]'\n"
            ) from exc

        return torch, TimesFm2_5ModelForPrediction

    def _resolve_torch_dtype(self, torch):
        if self.dtype == "float32":
            return torch.float32
        if self.dtype == "bfloat16":
            return torch.bfloat16
        if self.dtype == "float16":
            return torch.float16

        raise ValueError(
            f"Unsupported dtype={self.dtype!r}. Use 'float32', 'bfloat16', or 'float16'."
        )

    def _resolve_device(self, torch):
        if self.device == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"

        return self.device

    @staticmethod
    def _validate_loaded_model(model, loading_info: dict) -> None:
        if model.__class__.__name__ != "TimesFm2_5ModelForPrediction":
            raise RuntimeError(
                f"Expected TimesFm2_5ModelForPrediction, got {model.__class__.__name__}."
            )

        model_type = getattr(model.config, "model_type", None)
        if model_type != "timesfm2_5":
            raise RuntimeError(
                f"Expected model.config.model_type='timesfm2_5', got {model_type!r}."
            )

        missing = loading_info.get("missing_keys", [])
        if missing:
            raise RuntimeError(
                "TimesFM 2.5 checkpoint did not fully load. "
                f"Missing keys count={len(missing)}. "
                "Do not use this run as a baseline."
            )

        mismatched = loading_info.get("mismatched_keys", [])
        if mismatched:
            raise RuntimeError(
                "TimesFM 2.5 checkpoint did not fully load. "
                f"Mismatched keys count={len(mismatched)}. "
                "Do not use this run as a baseline."
            )
