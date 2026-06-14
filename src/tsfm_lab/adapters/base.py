from __future__ import annotations

from abc import ABC, abstractmethod

try:
    from typing import Self
except ImportError:  # Python 3.10 compatibility
    from typing_extensions import Self

import numpy as np

from tsfm_lab.core.result import ForecastResult


class BaseZeroShotForecaster(ABC):
    """Common interface for all zero-shot adapters and baseline controls.

    Implementations accept a validated or coercible ``X[T, F]`` context matrix
    and return a ``ForecastResult`` with the shared point/quantile contract.
    Stateful backends can override ``load``/``unload`` to cache heavyweight
    model objects across repeated forecasts.
    """

    model_name: str

    def load(self) -> Self:
        """Load and cache heavyweight backend objects, if the adapter supports it.

        The default implementation is a no-op so lightweight adapters do not
        need to implement session semantics. Stateful adapters should override
        this method and reuse cached model/pipeline objects across repeated
        ``forecast(...)`` calls.
        """

        return self

    def unload(self) -> None:
        """Release cached backend objects, if any."""

        return None

    def __enter__(self) -> Self:
        return self.load()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.unload()
        return None

    @abstractmethod
    def forecast(
        self,
        X: np.ndarray,
        quantiles: list[float],
        pred_len: int,
    ) -> ForecastResult:
        """
        Forecast future values from a [T, F] matrix.

        Parameters
        ----------
        X:
            Array with shape [T, F].

        quantiles:
            Sorted quantile levels.

        pred_len:
            Forecast horizon H.

        Returns
        -------
        ForecastResult
            point/mean: [H, F]
            quantiles: [Q, H, F]

            ``mean`` is retained as a legacy alias for the canonical point
            forecast. Inspect ``metadata["point_forecast_source"]`` before
            interpreting it as a statistical mean.
        """
        pass
