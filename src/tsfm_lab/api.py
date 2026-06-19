from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from tsfm_lab.core.registry import forecast_zero_shot


DEFAULT_FORECAST_VALUES_MODEL = "seasonal_naive"


def forecast_values(
    X: np.ndarray,
    quantiles: Sequence[float],
    pred_len: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return forecast arrays for the minimal benchmark interface.

    This thin wrapper matches the original benchmark request:

        X[T, F], quantiles, pred_len -> point[H, F], quantiles[Q, H, F]

    It intentionally hides backend selection from the function signature. The
    default route is a lightweight baseline so the minimal example runs without
    TSFM-specific dependencies. Use ``forecast_zero_shot(..., model_name=...)``
    when comparing specific foundation-model adapter routes.
    """

    result = forecast_zero_shot(
        X=X,
        quantiles=quantiles,
        pred_len=pred_len,
        model_name=DEFAULT_FORECAST_VALUES_MODEL,
    )
    return result.point, result.quantiles
