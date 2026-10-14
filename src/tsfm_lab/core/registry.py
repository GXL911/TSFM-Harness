from importlib import import_module
from typing import Any

from tsfm_lab.adapters.capabilities import (
    AdapterCapabilities,
    capabilities_for_model_name,
)


FORECASTER_REGISTRY: dict[str, tuple[str, str]] = {
    "last_value": (
        "tsfm_lab.adapters.baselines",
        "LastValueForecaster",
    ),
    "seasonal_naive": (
        "tsfm_lab.adapters.baselines",
        "SeasonalNaiveForecaster",
    ),
    "moving_average": (
        "tsfm_lab.adapters.baselines",
        "MovingAverageForecaster",
    ),
    "chronos2": (
        "tsfm_lab.adapters.chronos2_autogluon",
        "Chronos2AutoGluonForecaster",
    ),
    "chronos2_direct": (
        "tsfm_lab.adapters.chronos2_direct",
        "Chronos2DirectForecaster",
    ),
    "timesfm": (
        "tsfm_lab.adapters.timesfm_transformers",
        "TimesFMTransformersForecaster",
    ),
    "moirai2": (
        "tsfm_lab.adapters.moirai2_uni2ts",
        "Moirai2Uni2TSForecaster",
    ),
    "toto2": (
        "tsfm_lab.adapters.toto2",
        "Toto2Forecaster",
    ),
}


def get_forecaster_capabilities(model_name: str) -> AdapterCapabilities:
    """Return the audited capability contract for one registered model route."""

    if model_name not in FORECASTER_REGISTRY:
        available = ", ".join(sorted(FORECASTER_REGISTRY))
        raise ValueError(
            f"Unknown model_name={model_name!r}. Available models: {available}."
        )
    return capabilities_for_model_name(model_name)


def get_forecaster(model_name: str, **kwargs: Any):
    """Instantiate a registered forecaster by stable public model name."""

    if model_name not in FORECASTER_REGISTRY:
        available = ", ".join(sorted(FORECASTER_REGISTRY))
        raise ValueError(
            f"Unknown model_name={model_name!r}. " f"Available models: {available}."
        )

    module_name, class_name = FORECASTER_REGISTRY[model_name]
    module = import_module(module_name)
    forecaster_cls = getattr(module, class_name)

    return forecaster_cls(**kwargs)


def forecast_zero_shot(
    X,
    quantiles=(0.1, 0.5, 0.9),
    pred_len=24,
    model_name="chronos2",
    **forecaster_kwargs: Any,
):
    """Convenience wrapper around ``get_forecaster(...).forecast(...)``."""

    forecaster = get_forecaster(model_name, **forecaster_kwargs)

    return forecaster.forecast(
        X=X,
        quantiles=list(quantiles),
        pred_len=pred_len,
    )
