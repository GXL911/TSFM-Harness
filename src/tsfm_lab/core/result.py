from dataclasses import dataclass
from typing import Any

import numpy as np

from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import ForecastSemantics


@dataclass
class ForecastResult:
    """
    Standard forecast output returned by every zero-shot adapter.

    Shape contract
    --------------
    point:
        [H, F]. Canonical point forecast.

    point_kind:
        Semantic source of ``point``.

    semantics:
        Machine-checkable forecast semantics.

    quantiles:
        [Q, H, F]

    quantile_levels:
        length Q
    """

    point: np.ndarray
    quantiles: np.ndarray
    quantile_levels: list[float]
    model_name: str
    feature_names: list[str]
    point_kind: PointKind
    semantics: ForecastSemantics
    metadata: dict[str, Any]

    def validate(self) -> None:
        """Validate array ranks, aligned dimensions, finite values, and quantile levels."""

        if not isinstance(self.point, np.ndarray):
            raise TypeError("point must be a numpy array.")

        if not isinstance(self.quantiles, np.ndarray):
            raise TypeError("quantiles must be a numpy array.")

        if self.point.ndim != 2:
            raise ValueError(f"point must have shape [H, F], got {self.point.shape}.")

        if self.quantiles.ndim != 3:
            raise ValueError(
                f"quantiles must have shape [Q, H, F], got {self.quantiles.shape}."
            )

        q_count, horizon, feature_count = self.quantiles.shape

        if self.point.shape != (horizon, feature_count):
            raise ValueError(
                "point shape is inconsistent with quantiles shape: "
                f"point={self.point.shape}, quantiles={self.quantiles.shape}."
            )

        if not np.isfinite(self.point).all():
            raise ValueError("point contains NaN or Inf.")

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

        if not isinstance(self.point_kind, PointKind):
            try:
                self.point_kind = PointKind(self.point_kind)
            except ValueError as exc:
                raise ValueError(f"Invalid point_kind={self.point_kind!r}.") from exc

        if self.point_kind == PointKind.Q0_5_MEDIAN and 0.5 in self.quantile_levels:
            median_idx = self.quantile_levels.index(0.5)
            if not np.allclose(self.point, self.quantiles[median_idx], rtol=1e-5, atol=1e-6):
                raise ValueError(
                    "point_kind=q0.5_median requires point to match the requested "
                    "q=0.5 quantile slice."
                )

        if not isinstance(self.semantics, ForecastSemantics):
            try:
                self.semantics = ForecastSemantics(**self.semantics)
            except (TypeError, ValueError) as exc:
                raise TypeError("semantics must be a ForecastSemantics object.") from exc

        # Do not reorder or repair crossing quantile arrays here. Crossing is a
        # forecast diagnostic, not a shape-contract violation.
