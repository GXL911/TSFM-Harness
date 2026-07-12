"""Point-forecast semantics shared by all forecast results."""

from __future__ import annotations

from enum import Enum


class PointKind(str, Enum):
    """Semantic source of ``ForecastResult.point``."""

    BACKEND_MEAN = "backend_mean"
    Q0_5_MEDIAN = "q0.5_median"
    LAST_OBSERVATION = "last_observation"
    SEASONAL_LAG_OBSERVATION = "seasonal_lag_observation"
    ROLLING_WINDOW_MEAN = "rolling_window_mean"

