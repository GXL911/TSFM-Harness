from importlib import import_module
from typing import Any


FORECASTER_REGISTRY: dict[str, tuple[str, str]] = {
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


def get_forecaster(model_name: str, **kwargs: Any):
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
    forecaster = get_forecaster(model_name, **forecaster_kwargs)

    return forecaster.forecast(
        X=X,
        quantiles=list(quantiles),
        pred_len=pred_len,
    )
