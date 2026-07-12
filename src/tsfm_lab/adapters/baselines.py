"""Non-trained baseline controls.

These adapters are intentionally simple controls for the fake-holdout reference
matrix. They use the same public ``X[T, F] -> ForecastResult`` contract as TSFM
adapters, but do not fit learned parameters or use cross-feature information.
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


BASELINE_SEMANTICS = ForecastSemantics(
    input_layout=InputLayout.JOINT_MATRIX,
    cross_feature_semantics=CrossFeatureSemantics.RULE_INDEPENDENT,
    uncertainty_source=UncertaintySource.EMPIRICAL_RESIDUAL_QUANTILES,
    uses_future_covariates=False,
)


def _residual_quantile_array(
    *,
    point: np.ndarray,
    residuals: np.ndarray,
    quantiles: list[float],
) -> np.ndarray:
    """Build baseline quantile forecasts from empirical historical residuals.

    The baseline point rules are deterministic. To keep baselines inside the
    same probabilistic ``ForecastResult`` contract as TSFM adapters, each
    baseline estimates per-feature residual quantiles from its own historical
    one-step/seasonal/window errors and adds those residual quantiles to the
    point forecast. This is a sanity-control interval policy, not a calibrated
    uncertainty model for real-data claims.
    """
    if residuals.ndim != 2:
        raise ValueError(f"residuals must have shape [N, F], got {residuals.shape}.")
    if residuals.shape[0] == 0:
        raise ValueError("residuals must contain at least one historical error row.")
    if residuals.shape[1] != point.shape[1]:
        raise ValueError(
            "residual feature dimension must match point feature dimension: "
            f"residuals={residuals.shape}, point={point.shape}."
        )

    residual_q = np.quantile(residuals, quantiles, axis=0).astype(np.float32)
    return np.stack([point + residual_q[i] for i in range(len(quantiles))], axis=0)


def _validate_min_context(T: int, required: int, *, model_name: str) -> None:
    if T < required:
        raise ValueError(f"{model_name} requires at least {required} context rows, got T={T}.")


class LastValueForecaster(BaseZeroShotForecaster):
    """Persistence control that repeats the latest observed row.

    This is the lowest sanity floor for the harness: if a TSFM cannot beat a
    persistence rule on a given protocol, the adapter or benchmark setup needs
    close inspection before making model-quality claims.
    """

    model_name = "last_value"

    def forecast(
        self,
        X: Any,
        quantiles: list[float],
        pred_len: int,
    ):
        """Repeat the final observed row and add one-step residual quantiles."""

        prepared = prepare_forecast_input(X=X, quantiles=quantiles, pred_len=pred_len)
        _validate_min_context(prepared.X.shape[0], 2, model_name=self.model_name)

        point = np.repeat(prepared.X[-1:, :], prepared.pred_len, axis=0)
        residuals = prepared.X[1:] - prepared.X[:-1]
        quantile_array = _residual_quantile_array(
            point=point,
            residuals=residuals,
            quantiles=prepared.quantiles,
        )

        return build_adapter_result(
            point=point,
            quantiles=quantile_array,
            quantile_levels=prepared.quantiles,
            model_name=self.model_name,
            feature_names=prepared.feature_names,
            point_kind=PointKind.LAST_OBSERVATION,
            semantics=BASELINE_SEMANTICS,
            backend="baseline",
            model_id="baseline/last_value",
            input_contract="X[T,F] -> repeat X[-1] for all horizons",
            model_family="classical_baseline",
            current_adapter_variant="last_value_empirical_residual_quantiles",
            training_mode="non_trained_rule",
            residual_policy="one_step_residual_quantiles_per_feature",
        )


class SeasonalNaiveForecaster(BaseZeroShotForecaster):
    """Seasonality control that repeats the latest observed seasonal cycle.

    The default period is 24 because the synthetic reference data contains a
    daily-style seasonal component. Real-data protocols should set this from
    dataset frequency rather than relying on the default.
    """

    model_name = "seasonal_naive"

    def __init__(self, seasonal_period: int = 24) -> None:
        if seasonal_period <= 0:
            raise ValueError(f"seasonal_period must be positive, got {seasonal_period}.")
        self.seasonal_period = int(seasonal_period)

    def forecast(
        self,
        X: Any,
        quantiles: list[float],
        pred_len: int,
    ):
        """Repeat the latest seasonal cycle and add seasonal residual quantiles."""

        prepared = prepare_forecast_input(X=X, quantiles=quantiles, pred_len=pred_len)
        _validate_min_context(
            prepared.X.shape[0],
            self.seasonal_period + 1,
            model_name=self.model_name,
        )

        seasonal_block = prepared.X[-self.seasonal_period :, :]
        point = np.vstack(
            [seasonal_block[i % self.seasonal_period] for i in range(prepared.pred_len)]
        ).astype(np.float32)
        residuals = prepared.X[self.seasonal_period :] - prepared.X[: -self.seasonal_period]
        quantile_array = _residual_quantile_array(
            point=point,
            residuals=residuals,
            quantiles=prepared.quantiles,
        )

        return build_adapter_result(
            point=point,
            quantiles=quantile_array,
            quantile_levels=prepared.quantiles,
            model_name=self.model_name,
            feature_names=prepared.feature_names,
            point_kind=PointKind.SEASONAL_LAG_OBSERVATION,
            semantics=BASELINE_SEMANTICS,
            backend="baseline",
            model_id=f"baseline/seasonal_naive_p{self.seasonal_period}",
            input_contract="X[T,F] -> repeat latest seasonal cycle",
            model_family="classical_baseline",
            current_adapter_variant="seasonal_naive_empirical_residual_quantiles",
            training_mode="non_trained_rule",
            seasonal_period=self.seasonal_period,
            residual_policy="seasonal_lag_residual_quantiles_per_feature",
        )


class MovingAverageForecaster(BaseZeroShotForecaster):
    """Smoothing control that repeats the latest rolling-window mean.

    This baseline checks whether a model is doing better than a local smoothing
    rule. It is intentionally non-trained and does not model cross-feature
    interactions.
    """

    model_name = "moving_average"

    def __init__(self, window: int = 24) -> None:
        if window <= 0:
            raise ValueError(f"window must be positive, got {window}.")
        self.window = int(window)

    def forecast(
        self,
        X: Any,
        quantiles: list[float],
        pred_len: int,
    ):
        """Repeat the latest rolling-window mean and add residual quantiles."""

        prepared = prepare_forecast_input(X=X, quantiles=quantiles, pred_len=pred_len)
        _validate_min_context(prepared.X.shape[0], self.window + 1, model_name=self.model_name)

        point_row = prepared.X[-self.window :, :].mean(axis=0, keepdims=True)
        point = np.repeat(point_row, prepared.pred_len, axis=0).astype(np.float32)
        residuals = prepared.X[self.window :] - np.array(
            [
                prepared.X[i - self.window : i, :].mean(axis=0)
                for i in range(self.window, prepared.X.shape[0])
            ],
            dtype=np.float32,
        )
        quantile_array = _residual_quantile_array(
            point=point,
            residuals=residuals,
            quantiles=prepared.quantiles,
        )

        return build_adapter_result(
            point=point,
            quantiles=quantile_array,
            quantile_levels=prepared.quantiles,
            model_name=self.model_name,
            feature_names=prepared.feature_names,
            point_kind=PointKind.ROLLING_WINDOW_MEAN,
            semantics=BASELINE_SEMANTICS,
            backend="baseline",
            model_id=f"baseline/moving_average_w{self.window}",
            input_contract="X[T,F] -> repeat latest rolling-window mean",
            model_family="classical_baseline",
            current_adapter_variant="moving_average_empirical_residual_quantiles",
            training_mode="non_trained_rule",
            window=self.window,
            residual_policy="rolling_window_residual_quantiles_per_feature",
        )
