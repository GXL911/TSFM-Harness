from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from tsfm_lab.core.registry import forecast_zero_shot
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.execution.adapter import execute_forecast_request
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ModelRoute


def forecast_values(
    X: np.ndarray,
    quantiles: Sequence[float],
    pred_len: int,
    *,
    model_name: str,
    **forecaster_kwargs,
) -> tuple[np.ndarray, np.ndarray]:
    """Return forecast arrays for the minimal matrix compatibility interface.

    This path is intentionally small and is useful for adapter smoke tests or
    target-only research. Backend selection is explicit so the helper never
    hides model assumptions behind a generic-looking API.
    """

    result = forecast_zero_shot(
        X=X,
        quantiles=quantiles,
        pred_len=pred_len,
        model_name=model_name,
        **forecaster_kwargs,
    )
    return result.point, result.quantiles


def forecast_request(
    request: ForecastRequest,
    *,
    model_name: str,
    model_id: str | None = None,
    **adapter_kwargs: Any,
) -> ForecastResult:
    """Forecast one canonical request without durable runtime ceremony.

    This is the default research path for protocol-aware experiments. It keeps
    the full ``ForecastRequest`` semantics (covariates, masks, static features,
    quantiles) but deliberately does not create a ``ForecastJob``, ``RunEvent``
    stream, disk-backed run store, evaluation evidence, or acceptance report.

    Use the durable execution / benchmark layers only when crash recovery,
    resumability, cross-environment execution, or publication-grade evidence is
    actually required.
    """

    if not isinstance(request, ForecastRequest):
        raise TypeError("request must be a ForecastRequest.")
    route = ModelRoute.from_dict(
        model_name,
        model_id=model_id,
        adapter_kwargs=dict(adapter_kwargs),
    )
    return execute_forecast_request(request, route)
