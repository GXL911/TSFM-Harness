"""Dispatch model-specific saved evidence checks without creating a model."""

from importlib import import_module

from tsfm_lab.adapters.routes import ROUTE_DEFINITIONS


def verify_backend_evidence(request, route, forecast):
    if forecast.model_name != route.model_name:
        raise ValueError("committed forecast model name differs from the executing route.")
    definition = ROUTE_DEFINITIONS.get(route.model_name)
    module = definition.evidence_verifier if definition is not None else None
    if module is not None:
        import_module(module).verify_forecast_evidence(request, route, forecast)
