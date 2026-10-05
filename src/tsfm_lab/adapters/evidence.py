"""Dispatch model-specific saved evidence checks without creating a model."""

from importlib import import_module

_VERIFIERS = {"chronos2_direct": "tsfm_lab.adapters.chronos2_direct"}


def verify_backend_evidence(request, route, forecast):
    if forecast.model_name != route.model_name:
        raise ValueError("committed forecast model name differs from the executing route.")
    module = _VERIFIERS.get(route.model_name)
    if module is not None:
        import_module(module).verify_forecast_evidence(request, route, forecast)
