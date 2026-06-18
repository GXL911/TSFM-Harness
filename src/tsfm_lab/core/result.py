from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass
class ForecastResult:
    """
    Standard forecast output returned by every zero-shot adapter.

    Shape contract
    --------------
    point:
        [H, F]. Canonical point forecast exposed through the ``point`` property.

    mean:
        [H, F]. Backward-compatible storage field and legacy alias for
        ``point``. This is not guaranteed to be a statistical expectation:
        some probabilistic backends expose q0.5/median as their central point
        forecast. Check ``metadata['point_forecast_source']`` before making
        statistical claims about this field.

    quantiles:
        [Q, H, F]

    quantile_levels:
        length Q
    """

    mean: np.ndarray
    quantiles: np.ndarray
    quantile_levels: list[float]
    model_name: str
    feature_names: list[str]
    metadata: dict[str, Any]

    @property
    def point(self) -> np.ndarray:
        """Canonical point forecast with shape [H, F].

        This property intentionally returns ``mean`` for backward
        compatibility. New code should prefer ``result.point`` and inspect
        ``result.metadata['point_forecast_source']`` to distinguish a backend
        mean from a q0.5/median-derived central forecast.
        """

        return self.mean

    def validate(self) -> None:
        """Validate array ranks, aligned dimensions, finite values, and quantile levels."""

        if not isinstance(self.mean, np.ndarray):
            raise TypeError("mean must be a numpy array.")

        if not isinstance(self.quantiles, np.ndarray):
            raise TypeError("quantiles must be a numpy array.")

        if self.mean.ndim != 2:
            raise ValueError(f"mean must have shape [H, F], got {self.mean.shape}.")

        if self.quantiles.ndim != 3:
            raise ValueError(
                f"quantiles must have shape [Q, H, F], got {self.quantiles.shape}."
            )

        q_count, horizon, feature_count = self.quantiles.shape

        if self.mean.shape != (horizon, feature_count):
            raise ValueError(
                "mean shape is inconsistent with quantiles shape: "
                f"mean={self.mean.shape}, quantiles={self.quantiles.shape}."
            )

        if not np.isfinite(self.mean).all():
            raise ValueError("mean contains NaN or Inf.")

        if not np.isfinite(self.quantiles).all():
            raise ValueError("quantiles contains NaN or Inf.")

        if len(self.quantile_levels) != q_count:
            raise ValueError(
                f"len(quantile_levels)={len(self.quantile_levels)} but Q={q_count}."
            )

        if len(self.feature_names) != feature_count:
            raise ValueError(
                f"len(feature_names)={len(self.feature_names)} but F={feature_count}."
            )

        if not all(0.0 < q < 1.0 for q in self.quantile_levels):
            raise ValueError(f"All quantile levels must be in (0, 1): {self.quantile_levels}")

        if sorted(self.quantile_levels) != list(self.quantile_levels):
            raise ValueError(f"quantile_levels must be sorted: {self.quantile_levels}")

        # Do not reorder or repair crossing quantile arrays here. Crossing is a
        # forecast diagnostic, not a shape-contract violation.
