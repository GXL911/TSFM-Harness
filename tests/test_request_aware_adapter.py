from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.adapters.baselines import LastValueForecaster
from tsfm_lab.adapters.capabilities import (
    AdapterCapabilities,
    AdapterCapabilityError,
    CapabilitySupport,
)
from tsfm_lab.core.forecast_artifact import forecast_result_artifact_bytes
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)
from tsfm_lab.execution import adapter as execution_adapter
from tsfm_lab.execution.adapter import execute_forecast_request
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.tasks.origin import ForecastOrigin


REQUEST_AWARE_SEMANTICS = ForecastSemantics(
    input_layout=InputLayout.TARGET_COVARIATE_TABLE,
    cross_feature_semantics=CrossFeatureSemantics.RULE_INDEPENDENT,
    uncertainty_source=UncertaintySource.NATIVE_QUANTILES,
    uses_future_covariates=True,
)

REQUEST_AWARE_CAPABILITIES = AdapterCapabilities(
    request_native=True,
    multiple_targets=CapabilitySupport.UNSUPPORTED,
    past_covariates=CapabilitySupport.SUPPORTED,
    future_covariates=CapabilitySupport.SUPPORTED,
    static_features=CapabilitySupport.SUPPORTED,
    history_availability_mask=CapabilitySupport.SUPPORTED,
    joint_multi_series=CapabilitySupport.UNSUPPORTED,
    point_only=CapabilitySupport.SUPPORTED,
    quantile_forecast=CapabilitySupport.SUPPORTED,
)


def _target_only_request() -> ForecastRequest:
    return ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(target_start_index=4),
        series_key=(),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("price",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=pd.DataFrame({"price": [10.0, 11.0, 13.0, 16.0]}),
        history_available=pd.DataFrame(
            {"price": [True, True, True, True]},
            dtype=bool,
        ),
        future_known=pd.DataFrame(index=range(2)),
        static_features={},
    )


def _covariate_request() -> ForecastRequest:
    return ForecastRequest(
        task_fingerprint="b" * 64,
        origin=ForecastOrigin(target_start_index=4),
        series_key=("DE-LU",),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="15min",
        target_columns=("price",),
        past_covariates=("actual_load",),
        future_covariates=("load_forecast",),
        static_feature_names=("zone",),
        history=pd.DataFrame(
            {
                "price": [40.0, 41.0, 42.0, 43.0],
                "actual_load": [100.0, 101.0, np.nan, np.nan],
                "load_forecast": [110.0, 111.0, 112.0, 113.0],
            }
        ),
        history_available=pd.DataFrame(
            {
                "price": [True, True, True, True],
                "actual_load": [True, True, False, False],
                "load_forecast": [True, True, True, True],
            },
            dtype=bool,
        ),
        future_known=pd.DataFrame({"load_forecast": [120.0, 125.0]}),
        static_features={"zone": "DE-LU"},
    )


class _FutureKnownDiagnosticForecaster(BaseZeroShotForecaster):
    model_name = "request_aware_diagnostic"
    declared_capabilities = REQUEST_AWARE_CAPABILITIES

    def forecast(self, X: np.ndarray, quantiles: list[float], pred_len: int) -> ForecastResult:
        raise AssertionError("request-aware path must not use the legacy matrix projection")

    def forecast_request(self, request: ForecastRequest) -> ForecastResult:
        self.validate_request(request)
        assert request.past_covariates == ("actual_load",)
        assert not request.history_available["actual_load"].iloc[-2:].any()
        assert request.static_features == {"zone": "DE-LU"}

        point = request.future_known[["load_forecast"]].to_numpy(dtype=np.float32)
        quantiles = np.stack([point.copy() for _ in request.quantiles], axis=0)
        return ForecastResult(
            point=point,
            quantiles=quantiles,
            quantile_levels=list(request.quantiles),
            model_name=self.model_name,
            feature_names=list(request.target_columns),
            point_kind=PointKind.Q0_5_MEDIAN,
            semantics=REQUEST_AWARE_SEMANTICS,
            metadata={"consumed_future_known": True},
        )


class _WrongWidthRequestAwareForecaster(_FutureKnownDiagnosticForecaster):
    def forecast_request(self, request: ForecastRequest) -> ForecastResult:
        self.validate_request(request)
        point = np.zeros((request.horizon, 2), dtype=np.float32)
        quantiles = np.stack([point.copy() for _ in request.quantiles], axis=0)
        return ForecastResult(
            point=point,
            quantiles=quantiles,
            quantile_levels=list(request.quantiles),
            model_name=self.model_name,
            feature_names=["a", "b"],
            point_kind=PointKind.Q0_5_MEDIAN,
            semantics=REQUEST_AWARE_SEMANTICS,
            metadata={},
        )


def test_legacy_fallback_is_artifact_equivalent_to_pre_migration_projection() -> None:
    request = _target_only_request()
    forecaster = LastValueForecaster()
    with forecaster:
        expected = forecaster.forecast(
            X=request.legacy_target_matrix(),
            quantiles=list(request.quantiles),
            pred_len=request.horizon,
        )
    expected.feature_names = list(request.target_columns)
    expected.validate()

    actual = execute_forecast_request(
        request,
        ModelRoute.from_dict("last_value"),
    )

    assert forecast_result_artifact_bytes(actual) == forecast_result_artifact_bytes(expected)


def test_request_aware_adapter_consumes_covariates_masks_static_and_future_known(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forecaster = _FutureKnownDiagnosticForecaster()
    monkeypatch.setattr(execution_adapter, "get_forecaster", lambda *args, **kwargs: forecaster)

    result = execute_forecast_request(
        _covariate_request(),
        ModelRoute.from_dict("request_aware_diagnostic"),
    )

    np.testing.assert_array_equal(
        result.point,
        np.asarray([[120.0], [125.0]], dtype=np.float32),
    )
    assert result.feature_names == ["price"]
    assert result.metadata["consumed_future_known"] is True
    assert result.semantics.uses_future_covariates is True


def test_legacy_adapter_still_fails_closed_for_covariate_request() -> None:
    request = _covariate_request()

    with pytest.raises(AdapterCapabilityError, match="past covariates"):
        LastValueForecaster().forecast_request(request)


def test_execution_rejects_request_aware_output_with_wrong_target_width(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forecaster = _WrongWidthRequestAwareForecaster()
    monkeypatch.setattr(execution_adapter, "get_forecaster", lambda *args, **kwargs: forecaster)

    with pytest.raises(ValueError, match="output feature dimension"):
        execute_forecast_request(
            _covariate_request(),
            ModelRoute.from_dict("request_aware_diagnostic"),
        )
