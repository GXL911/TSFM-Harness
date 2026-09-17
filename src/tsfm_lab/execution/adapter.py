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
    """Execute one model-legal request through the current registered adapter seam.

    Existing adapters still expose the finite legacy ``X[T,F]`` interface. The
    strict request projection therefore fails closed if covariates/static fields
    or unavailable history would be discarded. The raw matrix projection has no
    column labels, so adapter-generated feature placeholders are rebound to the
    canonical ``ForecastRequest.target_columns`` before the result crosses back
    into the runtime/evaluation layers.
    """

    if not isinstance(request, ForecastRequest):
        raise TypeError("request must be a ForecastRequest.")
    if not isinstance(model_route, ModelRoute):
        raise TypeError("model_route must be a ModelRoute.")

    X = request.legacy_target_matrix()
    forecaster = get_forecaster(
        model_route.model_name,
        **_adapter_kwargs(model_route),
    )
    with forecaster:
        result = forecaster.forecast(
            X=X,
            quantiles=list(request.quantiles),
            pred_len=request.horizon,
        )

    if not isinstance(result, ForecastResult):
        raise TypeError("registered adapter must return ForecastResult.")
    result.validate()

    # ``legacy_target_matrix`` deliberately projects away dataframe labels. Any
    # names produced by an adapter on that route are therefore placeholders, not
    # semantic feature identity. Restore the request-owned target identity before
    # serialization/evaluation so the canonical forecast remains aligned to the
    # model-visible request.
    result.feature_names = list(request.target_columns)
    result.validate()
    return result
