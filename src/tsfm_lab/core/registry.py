from importlib import import_module
from typing import Any

from tsfm_lab.adapters.routes import ROUTE_DEFINITIONS

from tsfm_lab.adapters.capabilities import (
    AdapterCapabilities,
    capabilities_for_model_name,
)


FORECASTER_REGISTRY: dict[str, tuple[str, str]] = {
    name: (route.module, route.class_name) for name, route in ROUTE_DEFINITIONS.items()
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
