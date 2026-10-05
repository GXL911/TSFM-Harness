"""Chronos2 native target/covariate requests and legacy matrix compatibility.

One request is one native group. Unavailable history becomes NaN; observed
future targets are never part of the input. The upstream output named ``mean``
is its q0.5 median, not an expectation.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
import hashlib
import json

import numpy as np

from tsfm_lab._internal.canonical import fingerprint_json
from tsfm_lab.adapters._common import build_adapter_result, prepare_forecast_input
from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)
from tsfm_lab.protocol.request import ForecastRequest


DEFAULT_CHRONOS2_DIRECT_MODEL_ID = "amazon/chronos-2"
DEFAULT_BATCH_SIZE = 256


def chronos2_request_payload(request: ForecastRequest) -> dict[str, Any]:
    """Translate variable roles and visibility into Chronos2's native API.

    Known-future variables occur in both past_covariates (their history) and
    future_covariates (the legal future values). Past-only variables never
    acquire a future array. False mask cells are redacted even if a caller has
    retained a finite value there.
    """

    request.__post_init__()
    if request.static_feature_names:
        raise ValueError("Chronos2 native requests do not support static features.")
    history = request.history.to_numpy(dtype=np.float32, copy=True)
    available = request.history_available.to_numpy(dtype=bool)
    if not np.isfinite(history[available]).all():
        raise ValueError("available history must contain finite numeric values.")
    history[~available] = np.nan
    if not available[:, : len(request.target_columns)].any(axis=0).all():
        raise ValueError("each target must have at least one available history value.")
    future = request.future_known.to_numpy(dtype=np.float32, copy=True)
    if not np.isfinite(future).all():
        raise ValueError("future_known must contain finite numeric values.")
    target_count = len(request.target_columns)
    covariate_names = request.past_covariates + request.future_covariates
    return {
        "target": history[:, :target_count].T.copy(),
        "past_covariates": {
            name: history[:, target_count + index].copy()
            for index, name in enumerate(covariate_names)
        },
        "future_covariates": {
            name: future[:, index].copy() for index, name in enumerate(request.future_covariates)
        },
    }


def chronos2_payload_document(
    payload: dict[str, Any],
    request: ForecastRequest,
) -> dict[str, Any]:
    """Inspectable float32 backend input; JSON null denotes masked NaN."""

    def values(array: np.ndarray) -> Any:
        if array.ndim == 2:
            return [values(row) for row in array]
        return [float(value) if np.isfinite(value) else None for value in array]

    return {
        "target_columns": list(request.target_columns),
        "target": values(payload["target"]),
        "past_covariates": {
            name: values(array) for name, array in payload["past_covariates"].items()
        },
        "future_covariates": {
            name: values(array) for name, array in payload["future_covariates"].items()
        },
    }


def _as_numpy(value: Any) -> np.ndarray:
    if hasattr(value, "detach"):
        value = value.detach().cpu().float().numpy()
    return np.asarray(value, dtype=np.float32)


def _lazy_import_chronos2() -> Any:
    try:
        from chronos import Chronos2Pipeline
    except ImportError as exc:
        raise ImportError(
            "Chronos2 direct backend requires `chronos-forecasting`. "
            "Install a dedicated environment with:\n\n"
            "    python -m pip install -r constraints/chronos2_direct.txt\n"
        ) from exc

    return Chronos2Pipeline


def _chronos2_direct_outputs_to_arrays(
    *,
    raw_quantiles: object,
    raw_mean: object,
    requested_quantiles: list[float],
    pred_len: int,
    n_features: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Convert Chronos2 direct outputs to project arrays.

    The direct API returns one entry per batch item. This harness submits one
    multivariate item, whose backend layout is ``quantiles[0][F, H, Q]`` and
    ``mean[0][F, H]``; the project contract is ``point[H, F]`` and
    ``quantiles[Q, H, F]``.
    """

    if not isinstance(raw_quantiles, Sequence) or len(raw_quantiles) != 1:
        raise ValueError("Chronos2 direct must return exactly one quantile output.")
    if not isinstance(raw_mean, Sequence) or len(raw_mean) != 1:
        raise ValueError("Chronos2 direct must return exactly one mean output.")

    q0 = _as_numpy(raw_quantiles[0])
    m0 = _as_numpy(raw_mean[0])

    if q0.ndim != 3:
        raise ValueError(f"Expected quantiles[0] shape [F,H,Q], got {q0.shape}.")
    if m0.ndim != 2:
        raise ValueError(f"Expected mean[0] shape [F,H], got {m0.shape}.")

    if q0.shape[0] != n_features:
        raise ValueError(f"Expected {n_features} features, got {q0.shape[0]}.")
    if m0.shape[0] != n_features:
        raise ValueError(f"Expected {n_features} mean features, got {m0.shape[0]}.")

    if q0.shape[1] < pred_len:
        raise ValueError(
            f"Chronos2 quantile horizon {q0.shape[1]} is shorter than pred_len={pred_len}."
        )
    if m0.shape[1] < pred_len:
        raise ValueError(
            f"Chronos2 mean horizon {m0.shape[1]} is shorter than pred_len={pred_len}."
        )

    if q0.shape[2] != len(requested_quantiles):
        raise ValueError(
            f"Expected {len(requested_quantiles)} quantile channels, got {q0.shape[2]}."
        )

    mean = m0[:, :pred_len].T
    quantiles = q0[:, :pred_len, :].transpose(2, 1, 0)

    if not np.isfinite(mean).all():
        raise ValueError("Chronos2 direct mean output contains NaN or Inf.")
    if not np.isfinite(quantiles).all():
        raise ValueError("Chronos2 direct quantile output contains NaN or Inf.")

    return mean.astype(np.float32), quantiles.astype(np.float32)


class Chronos2DirectForecaster(BaseZeroShotForecaster):
    """Zero-shot Chronos2 direct multivariate forecaster."""

    model_name = "chronos2_direct"

    def __init__(
        self,
        model_id: str = DEFAULT_CHRONOS2_DIRECT_MODEL_ID,
        device_map: str = "cpu",
        batch_size: int = DEFAULT_BATCH_SIZE,
        revision: str | None = None,
    ) -> None:
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError("batch_size must be a positive integer.")
        if revision is not None and (not isinstance(revision, str) or not revision.strip()):
            raise ValueError("revision must be None or a non-empty string.")
        self.model_id = model_id
        self.device_map = device_map
        self.batch_size = batch_size
        self.revision = revision
        self._pipeline = None

    def load(self):
        """Load and cache the Chronos2Pipeline for repeated forecasts."""

        if self._pipeline is None:
            Chronos2Pipeline = _lazy_import_chronos2()
            kwargs = {} if self.revision is None else {"revision": self.revision}
            self._pipeline = Chronos2Pipeline.from_pretrained(
                self.model_id,
                device_map=self.device_map,
                **kwargs,
            )
        return self

    def unload(self) -> None:
        """Release the cached Chronos2Pipeline reference."""

        self._pipeline = None

    def validate_request(self, request: ForecastRequest) -> None:
        super().validate_request(request)
        # Numeric/visibility checks also run before a session loads a checkpoint.
        chronos2_request_payload(request)

    def forecast_request(self, request: ForecastRequest):
        """Consume one native target/covariate group with explicit visibility."""

        self.validate_request(request)
        payload = chronos2_request_payload(request)
        pipeline = self.load()._pipeline
        context_length = len(request.history)
        context_limit = getattr(pipeline, "model_context_length", None)
        if context_limit is not None and context_length > context_limit:
            raise ValueError(
                "native request exceeds model context length; silent truncation refused."
            )
        trained_quantiles = getattr(pipeline, "quantiles", None)
        if (
            request.quantiles
            and trained_quantiles
            and (
                min(request.quantiles) < min(trained_quantiles)
                or max(request.quantiles) > max(trained_quantiles)
            )
        ):
            raise ValueError("requested quantiles exceed checkpoint support; clipping refused.")
        config = getattr(getattr(pipeline, "model", None), "config", None)
        resolved_revision = getattr(config, "_commit_hash", None)
        if self.revision and len(self.revision) == 40 and resolved_revision != self.revision:
            raise ValueError("loaded checkpoint revision does not match requested revision.")
        raw_quantiles, raw_median = pipeline.predict_quantiles(
            inputs=[payload],
            prediction_length=request.horizon,
            quantile_levels=list(request.quantiles),
            batch_size=self.batch_size,
            context_length=context_length,
            cross_learning=False,
        )
        point, quantile_array = _chronos2_direct_outputs_to_arrays(
            raw_quantiles=raw_quantiles,
            raw_mean=raw_median,
            requested_quantiles=list(request.quantiles),
            pred_len=request.horizon,
            n_features=len(request.target_columns),
        )
        if _as_numpy(raw_median[0]).shape[1] != request.horizon or (
            _as_numpy(raw_quantiles[0]).shape[1] != request.horizon
        ):
            raise ValueError("native backend horizon must exactly match request horizon.")
        document = chronos2_payload_document(payload, request)
        payload_sha256 = hashlib.sha256(
            json.dumps(
                document,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode()
        ).hexdigest()
        result = build_adapter_result(
            point=point,
            quantiles=quantile_array,
            quantile_levels=list(request.quantiles),
            model_name=self.model_name,
            feature_names=list(request.target_columns),
            point_kind=PointKind.Q0_5_MEDIAN,
            semantics=ForecastSemantics(
                input_layout=InputLayout.TARGET_COVARIATE_TABLE,
                cross_feature_semantics=CrossFeatureSemantics.LEARNED_JOINT,
                uncertainty_source=(
                    UncertaintySource.NATIVE_QUANTILES
                    if request.quantiles
                    else UncertaintySource.POINT_ONLY
                ),
                uses_future_covariates=bool(request.future_covariates),
            ),
            backend="chronos2_direct",
            model_family="chronos2",
            model_id=self.model_id,
            requested_revision=self.revision,
            resolved_revision=resolved_revision,
            current_adapter_variant="direct_native_request",
            input_contract="one native target/past_covariates/future_covariates group",
            backend_input_sha256=payload_sha256,
            target_columns=list(request.target_columns),
            past_covariate_columns=list(request.past_covariates),
            future_covariate_columns=list(request.future_covariates),
            unavailable_history_cells=int((~request.history_available.to_numpy(dtype=bool)).sum()),
            context_length=context_length,
            cross_learning=False,
            device_map=self.device_map,
            batch_size=self.batch_size,
            raw_quantiles_shape=list(_as_numpy(raw_quantiles[0]).shape),
            raw_mean_shape=list(_as_numpy(raw_median[0]).shape),
        )
        result.validate_request_alignment(request)
        return result

    def forecast(
        self,
        X: Any,
        quantiles: list[float],
        pred_len: int,
    ):
        """Run the direct tensor/list Chronos2 multivariate prediction path."""

        prepared = prepare_forecast_input(
            X=X,
            quantiles=quantiles,
            pred_len=pred_len,
        )

        pipeline = self.load()._pipeline

        # Chronos2 direct expects feature-major multivariate input ``[F, T]``.
        # ``copy()`` avoids backend-side surprises with transpose views.
        chronos_input = np.asarray(prepared.X.T, dtype=np.float32).copy()

        raw_quantiles, raw_mean = pipeline.predict_quantiles(
            inputs=[chronos_input],
            prediction_length=prepared.pred_len,
            quantile_levels=prepared.quantiles,
            batch_size=self.batch_size,
        )

        mean, quantile_array = _chronos2_direct_outputs_to_arrays(
            raw_quantiles=raw_quantiles,
            raw_mean=raw_mean,
            requested_quantiles=prepared.quantiles,
            pred_len=prepared.pred_len,
            n_features=prepared.X.shape[1],
        )

        return build_adapter_result(
            point=mean,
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
            backend="chronos2_direct",
            model_id=self.model_id,
            input_contract="X[T,F] -> inputs=[X.T.copy()]",
            model_family="chronos2",
            current_adapter_variant="direct_tensor_joint_quantiles",
            device_map=self.device_map,
            batch_size=self.batch_size,
            raw_quantiles_shape=list(_as_numpy(raw_quantiles[0]).shape),
            raw_mean_shape=list(_as_numpy(raw_mean[0]).shape),
        )


def verify_forecast_evidence(request, route, forecast):
    """Reconstruct native input and checkpoint binding without loading Chronos."""
    backend = chronos2_payload_document(chronos2_request_payload(request), request)
    forecast_metadata = forecast.metadata
    if fingerprint_json(backend) != forecast_metadata["backend_input_sha256"]:
        raise ValueError("Chronos2 backend input differs from the lawful saved request.")
    route_config = route.to_dict()
    revision = route_config["adapter_kwargs"].get("revision")
    if route.model_id is not None and forecast_metadata["model_id"] != route.model_id:
        raise ValueError("Chronos2 actual model ID differs from the frozen route.")
    if revision is not None and forecast_metadata["requested_revision"] != revision:
        raise ValueError("Chronos2 requested revision differs from the frozen route.")
    if (
        revision is not None
        and len(revision) == 40
        and forecast_metadata["resolved_revision"] != revision
    ):
        raise ValueError("Chronos2 actual revision differs from the frozen route.")
