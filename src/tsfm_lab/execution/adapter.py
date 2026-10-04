from __future__ import annotations

import json
import uuid
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable

from tsfm_lab.core.registry import get_forecaster
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.runtime.codec import forecast_request_fingerprint


def _adapter_kwargs(model_route: ModelRoute) -> dict[str, Any]:
    kwargs = json.loads(model_route.adapter_kwargs_json)
    if model_route.model_id is not None:
        existing = kwargs.get("model_id")
        if existing is not None and existing != model_route.model_id:
            raise ValueError(
                "ModelRoute.model_id conflicts with adapter_kwargs['model_id']."
            )
        kwargs["model_id"] = model_route.model_id
    return kwargs


def _finalize_forecast_result(
    result: ForecastResult,
    request: ForecastRequest,
) -> ForecastResult:
    if not isinstance(result, ForecastResult):
        raise TypeError("registered adapter must return ForecastResult.")
    result.validate_request_alignment(request)
    return result


@dataclass(frozen=True)
class AdapterSessionExecution:
    """One forecast plus non-semantic adapter-session provenance."""

    forecast: ForecastResult
    session_id: str
    model_route_fingerprint: str
    cache_hit: bool


class ForecastAdapterSession:
    """Reuse loaded forecasters across jobs without changing job identity.

    Cache keys are full ``ModelRoute`` fingerprints, so model name, model id,
    and adapter kwargs all participate in physical session selection. Session
    identity and cache-hit state are execution provenance only and never enter
    ``ForecastJob`` identity.

    The session is intentionally single-owner and synchronous for Gate 0.
    Provider concurrency and distributed scheduling are separate concerns.
    """

    def __init__(
        self,
        *,
        forecaster_factory: Callable[..., Any] | None = None,
        session_id: str | None = None,
    ) -> None:
        self._forecaster_factory = forecaster_factory or get_forecaster
        self._session_id = session_id or uuid.uuid4().hex
        if not isinstance(self._session_id, str) or not self._session_id:
            raise ValueError("session_id must be a non-empty string.")
        self._forecasters: dict[str, Any] = {}
        self._closed = False

    @property
    def session_id(self) -> str:
        return self._session_id

    @property
    def cached_route_fingerprints(self) -> tuple[str, ...]:
        return tuple(self._forecasters)

    def execute(
        self,
        request: ForecastRequest,
        model_route: ModelRoute,
    ) -> AdapterSessionExecution:
        if self._closed:
            raise RuntimeError("ForecastAdapterSession is closed.")
        if not isinstance(request, ForecastRequest):
            raise TypeError("request must be a ForecastRequest.")
        if not isinstance(model_route, ModelRoute):
            raise TypeError("model_route must be a ModelRoute.")

        route_fingerprint = model_route.fingerprint()
        cache_hit = route_fingerprint in self._forecasters
        if cache_hit:
            forecaster = self._forecasters[route_fingerprint]
        else:
            forecaster = self._forecaster_factory(
                model_route.model_name,
                **_adapter_kwargs(model_route),
            )

        # Registered BaseZeroShotForecaster routes expose validate_request().
        # Run preflight before load() so unsupported requests cannot pay backend
        # import/checkpoint costs. Keep duck typing intact for external test
        # doubles that have not opted into the capability contract.
        owned_request = deepcopy(request)
        expected_request_fingerprint = forecast_request_fingerprint(owned_request)
        validate_request = getattr(forecaster, "validate_request", None)
        if callable(validate_request):
            validate_request(owned_request)
        if forecast_request_fingerprint(owned_request) != expected_request_fingerprint:
            raise RuntimeError("adapter mutated the model-visible request during preflight.")

        if not cache_hit:
            loaded = forecaster.load()
            if loaded is not forecaster:
                raise TypeError("forecaster.load() must return self for session reuse.")
            self._forecasters[route_fingerprint] = forecaster

        # Backend code receives an owned copy, never the scheduled request.
        result = forecaster.forecast_request(owned_request)
        if forecast_request_fingerprint(owned_request) != expected_request_fingerprint:
            raise RuntimeError("adapter mutated the model-visible request.")
        return AdapterSessionExecution(
            forecast=_finalize_forecast_result(result, request),
            session_id=self._session_id,
            model_route_fingerprint=route_fingerprint,
            cache_hit=cache_hit,
        )

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        errors: list[Exception] = []
        for forecaster in reversed(tuple(self._forecasters.values())):
            try:
                forecaster.unload()
            except Exception as exc:
                errors.append(exc)
        self._forecasters.clear()
        if errors:
            first = errors[0]
            raise RuntimeError(
                f"failed to unload {len(errors)} cached forecaster(s); "
                f"first error: {type(first).__name__}: {first}"
            ) from first

    def __enter__(self) -> ForecastAdapterSession:
        if self._closed:
            raise RuntimeError("ForecastAdapterSession is closed.")
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()


def execute_forecast_request(
    request: ForecastRequest,
    model_route: ModelRoute,
) -> ForecastResult:
    """One-shot compatibility wrapper around the canonical adapter-session seam."""

    with ForecastAdapterSession() as session:
        return session.execute(request, model_route).forecast
