from __future__ import annotations

import json
from typing import Any

from tsfm_lab.core.registry import get_forecaster
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ModelRoute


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


def execute_forecast_request(
    request: ForecastRequest,
    model_route: ModelRoute,
) -> ForecastResult:
    """Execute one model-legal request through the registered adapter seam.

    The execution layer now preserves the complete canonical ``ForecastRequest``
    until adapter dispatch. Legacy target-only adapters inherit the strict
    ``BaseZeroShotForecaster.forecast_request`` fallback, which projects through
    ``legacy_target_matrix`` and therefore keeps the previous fail-closed
    behavior when covariates, static fields, or unavailable history would be
    discarded. Request-aware adapters may override that method and consume the
    full request directly.

    Forecast feature identity remains request-owned. Adapter-produced feature
    labels are rebound to ``request.target_columns`` before the result crosses
    back into runtime/evaluation truth.
    """

    if not isinstance(request, ForecastRequest):
        raise TypeError("request must be a ForecastRequest.")
    if not isinstance(model_route, ModelRoute):
        raise TypeError("model_route must be a ModelRoute.")

    forecaster = get_forecaster(
        model_route.model_name,
        **_adapter_kwargs(model_route),
    )
    with forecaster:
        result = forecaster.forecast_request(request)

    if not isinstance(result, ForecastResult):
        raise TypeError("registered adapter must return ForecastResult.")
    result.validate()

    if result.point.shape[1] != len(request.target_columns):
        raise ValueError(
            "registered adapter output feature dimension must equal "
            "ForecastRequest.target_columns."
        )
    result.feature_names = list(request.target_columns)
    result.validate()
    return result
