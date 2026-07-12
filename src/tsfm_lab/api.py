from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from tsfm_lab.core.registry import forecast_zero_shot



def forecast_values(
    X: np.ndarray,
    quantiles: Sequence[float],
    pred_len: int,
    *,
    model_name: str,
    **forecaster_kwargs,
) -> tuple[np.ndarray, np.ndarray]:
    """Return forecast arrays for the minimal benchmark interface.

    This thin wrapper matches the original benchmark request:

        X[T, F], quantiles, pred_len -> point[H, F], quantiles[Q, H, F]

    Backend selection is explicit. A generic-looking helper must not silently
    choose a seasonal rule or a foundation model, because that would add hidden
    context-length and algorithm assumptions to the public contract.
    """

    result = forecast_zero_shot(
        X=X,
        quantiles=quantiles,
        pred_len=pred_len,
        model_name=model_name,
        **forecaster_kwargs,
    )
    return result.point, result.quantiles
