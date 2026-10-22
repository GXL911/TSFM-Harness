from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.adapters.capabilities import (
    AdapterCapabilityError,
    CapabilitySupport,
    FrequencyRequirement,
    REGISTERED_ADAPTER_CAPABILITIES,
)
from tsfm_lab.adapters.chronos2_autogluon import Chronos2AutoGluonForecaster
from tsfm_lab.adapters.moirai2_uni2ts import Moirai2Uni2TSForecaster
from tsfm_lab.core.registry import (
    FORECASTER_REGISTRY,
    get_forecaster,
    get_forecaster_capabilities,
)
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.tasks.origin import ForecastOrigin


def _request(
    *,
    target_columns: tuple[str, ...] = ("y",),
    past_covariates: tuple[str, ...] = (),
    future_covariates: tuple[str, ...] = (),
    static_feature_names: tuple[str, ...] = (),
    unavailable_history: bool = False,
    quantiles: tuple[float, ...] = (0.1, 0.5, 0.9),
    frequency: str | None = "h",
) -> ForecastRequest:
    history_columns = target_columns + past_covariates + future_covariates
    history = pd.DataFrame(
        {
            name: np.arange(4, dtype=np.float32) + index * 10
            for index, name in enumerate(history_columns)
        }
    )
    available = pd.DataFrame(
        True,
        index=history.index,
        columns=history_columns,
        dtype=bool,
    )
    if unavailable_history:
        column = past_covariates[0] if past_covariates else target_columns[0]
        history.loc[history.index[-1], column] = np.nan
        available.loc[available.index[-1], column] = False

    future_known = pd.DataFrame(
        {
            name: np.arange(2, dtype=np.float32) + 100 + index * 10
            for index, name in enumerate(future_covariates)
        },
        index=range(2),
    )
    static_features = {
        name: f"value-{index}" for index, name in enumerate(static_feature_names)
    }
    return ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(target_start_index=4, origin_id="capability-origin"),
        series_key=("series-a",),
        horizon=2,
        quantiles=quantiles,
        frequency=frequency,
        target_columns=target_columns,
        past_covariates=past_covariates,
        future_covariates=future_covariates,
        static_feature_names=static_feature_names,
        history=history,
        history_available=available,
        future_known=future_known,
        static_features=static_features,
    )


def test_every_registered_route_has_exactly_one_audited_capability_profile() -> None:
    assert set(REGISTERED_ADAPTER_CAPABILITIES) == set(FORECASTER_REGISTRY)

    for model_name in FORECASTER_REGISTRY:
        forecaster = get_forecaster(model_name)
        assert forecaster.capabilities == get_forecaster_capabilities(model_name)


def test_native_routes_override_legacy_fallback() -> None:
    for model_name in FORECASTER_REGISTRY:
        forecaster = get_forecaster(model_name)
        if model_name in ("chronos2_direct", "timesfm3_native"):
            assert type(forecaster).forecast_request is not BaseZeroShotForecaster.forecast_request
            assert forecaster.capabilities.request_native is True
            continue
        assert type(forecaster).forecast_request is BaseZeroShotForecaster.forecast_request
        assert forecaster.capabilities.request_native is False


def test_all_current_routes_support_multiple_target_columns_but_not_joint_multi_series() -> None:
    request = _request(target_columns=("y", "z"))

    for model_name in FORECASTER_REGISTRY:
        capabilities = get_forecaster_capabilities(model_name)
        assert capabilities.multiple_targets is CapabilitySupport.SUPPORTED
        assert capabilities.joint_multi_series is CapabilitySupport.UNSUPPORTED
        assert not any("multiple target" in error for error in capabilities.incompatibilities(request))


def test_rich_request_is_representable_by_core_but_rejected_by_current_routes() -> None:
    request = _request(
        past_covariates=("observed",),
        future_covariates=("known",),
        static_feature_names=("region",),
        unavailable_history=True,
    )

    for model_name in FORECASTER_REGISTRY:
        capabilities = get_forecaster_capabilities(model_name)
        if model_name in ("chronos2_direct", "timesfm3_native"):
            assert capabilities.past_covariates is CapabilitySupport.SUPPORTED
            assert capabilities.future_covariates is CapabilitySupport.SUPPORTED
            assert capabilities.history_availability_mask is CapabilitySupport.SUPPORTED
            assert capabilities.static_features is CapabilitySupport.UNSUPPORTED
            with pytest.raises(AdapterCapabilityError, match="static features"):
                get_forecaster(model_name).validate_request(request)
            continue
        assert capabilities.past_covariates is CapabilitySupport.UNSUPPORTED
        assert capabilities.future_covariates is CapabilitySupport.UNSUPPORTED
        assert capabilities.static_features is CapabilitySupport.UNSUPPORTED
        assert capabilities.history_availability_mask is CapabilitySupport.UNSUPPORTED

    with pytest.raises(AdapterCapabilityError) as exc_info:
        get_forecaster("last_value").validate_request(request)

    message = str(exc_info.value)
    assert "past covariates" in message
    assert "future covariates" in message
    assert "static features" in message
    assert "history availability" in message


def test_point_only_support_is_route_specific_and_fail_closed_when_unverified() -> None:
    request = _request(quantiles=())

    for model_name in ("last_value", "seasonal_naive", "moving_average", "timesfm"):
        assert get_forecaster_capabilities(model_name).point_only is CapabilitySupport.SUPPORTED
        get_forecaster(model_name).validate_request(request)

    assert get_forecaster_capabilities("moirai2").point_only is CapabilitySupport.SUPPORTED
    get_forecaster("moirai2", freq="h").validate_request(request)

    get_forecaster("chronos2_direct").validate_request(request)
    for model_name in ("chronos2",):
        assert get_forecaster_capabilities(model_name).point_only is CapabilitySupport.UNVERIFIED
        forecaster = get_forecaster(model_name, **({"freq": "h"} if model_name == "chronos2" else {}))
        with pytest.raises(AdapterCapabilityError, match="point-only requests are not verified"):
            forecaster.validate_request(request)

    assert get_forecaster_capabilities("toto2").point_only is CapabilitySupport.UNSUPPORTED
    with pytest.raises(AdapterCapabilityError, match="point-only requests are unsupported"):
        get_forecaster("toto2").validate_request(request)


def test_fixed_quantile_routes_reject_unsupported_levels_before_backend_work() -> None:
    request = _request(quantiles=(0.05, 0.5, 0.95))

    for model_name in ("timesfm", "toto2"):
        capabilities = get_forecaster_capabilities(model_name)
        assert capabilities.supported_quantile_levels == (
            0.1,
            0.2,
            0.3,
            0.4,
            0.5,
            0.6,
            0.7,
            0.8,
            0.9,
        )
        with pytest.raises(AdapterCapabilityError, match="outside the route's supported levels"):
            get_forecaster(model_name).validate_request(request)


def test_frequency_configured_routes_fail_closed_on_missing_or_mismatched_frequency() -> None:
    request = _request(frequency="h")

    for forecaster in (
        Chronos2AutoGluonForecaster(freq=None),
        Moirai2Uni2TSForecaster(freq=None),
    ):
        assert (
            forecaster.capabilities.frequency_requirement
            is FrequencyRequirement.ADAPTER_CONFIG_REQUIRED
        )
        with pytest.raises(AdapterCapabilityError, match="requires adapter configuration `freq`"):
            forecaster.validate_request(request)

    Chronos2AutoGluonForecaster(freq="h").validate_request(request)
    Moirai2Uni2TSForecaster(freq="60min").validate_request(request)

    with pytest.raises(AdapterCapabilityError, match="incompatible with request.frequency"):
        Chronos2AutoGluonForecaster(freq="D").validate_request(request)


def test_non_frequency_routes_do_not_invent_frequency_requirements() -> None:
    request = _request(frequency=None)
    for model_name in (
        "last_value",
        "seasonal_naive",
        "moving_average",
        "chronos2_direct",
        "timesfm",
        "toto2",
    ):
        assert (
            get_forecaster_capabilities(model_name).frequency_requirement
            is FrequencyRequirement.NOT_USED
        )
        if model_name != "chronos2_direct":
            # Chronos2 direct is intentionally blocked here only by its point/quantile
            # route semantics when those are requested, not by frequency.
            get_forecaster(model_name).validate_request(request)


def test_unknown_route_has_no_invented_capability_profile() -> None:
    with pytest.raises(ValueError, match="Unknown model_name"):
        get_forecaster_capabilities("not-a-model")
