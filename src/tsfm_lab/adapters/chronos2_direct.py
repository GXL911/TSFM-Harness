"""Chronos2 direct multivariate adapter.

Input mode:
    X[T,F] -> inputs=[X.T.copy()] native multivariate task.

Output:
    Chronos2 quantiles[0][F,H,Q] and mean[0][F,H]
    -> ForecastResult(point[H,F], quantiles[Q,H,F]).

Important:
    This adapter uses the direct tensor/list Chronos2Pipeline API.
    It does not use predict_df, future_df, or covariates.
    Chronos2Pipeline returns q0.5 median as `mean` in this path.
"""

from __future__ import annotations

from collections.abc import Sequence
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


DEFAULT_CHRONOS2_DIRECT_MODEL_ID = "amazon/chronos-2"
DEFAULT_BATCH_SIZE = 256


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

    if not isinstance(raw_quantiles, Sequence) or len(raw_quantiles) < 1:
        raise ValueError("Chronos2 direct returned no quantile outputs.")
    if not isinstance(raw_mean, Sequence) or len(raw_mean) < 1:
        raise ValueError("Chronos2 direct returned no mean outputs.")

    q0 = np.asarray(raw_quantiles[0], dtype=np.float32)
    m0 = np.asarray(raw_mean[0], dtype=np.float32)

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
    ) -> None:
        self.model_id = model_id
        self.device_map = device_map
        self.batch_size = batch_size
        self._pipeline = None

    def load(self):
        """Load and cache the Chronos2Pipeline for repeated forecasts."""

        if self._pipeline is None:
            Chronos2Pipeline = _lazy_import_chronos2()
            self._pipeline = Chronos2Pipeline.from_pretrained(
                self.model_id,
                device_map=self.device_map,
            )
        return self

    def unload(self) -> None:
        """Release the cached Chronos2Pipeline reference."""

        self._pipeline = None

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
            raw_quantiles_shape=list(np.asarray(raw_quantiles[0]).shape),
            raw_mean_shape=list(np.asarray(raw_mean[0]).shape),
        )
