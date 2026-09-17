from __future__ import annotations

from abc import ABC, abstractmethod

try:
    from typing import Self
except ImportError:  # Python 3.10 compatibility
    from typing_extensions import Self

import numpy as np

from tsfm_lab.core.result import ForecastResult
from tsfm_lab.protocol.request import ForecastRequest


class BaseZeroShotForecaster(ABC):
    """Common interface for registered forecasting adapters and controls.

    ``forecast_request`` is the canonical execution entry. Its default
    implementation preserves the historical finite ``X[T, F]`` adapter contract
    by projecting a compatible :class:`ForecastRequest` through
    ``legacy_target_matrix()`` and calling ``forecast``. Existing target-only
    adapters therefore require no migration, while request-aware adapters may
    override ``forecast_request`` to consume covariates, masks, static features,
    and other request semantics without changing the execution/runtime layers.
    """

    model_name: str

    def load(self) -> Self:
        """Load and cache heavyweight backend objects, if the adapter supports it.

        The default implementation is a no-op so lightweight adapters do not
        need to implement session semantics. Stateful adapters should override
        this method and reuse cached model/pipeline objects across repeated
        forecast calls.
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

    def forecast_request(self, request: ForecastRequest) -> ForecastResult:
        """Forecast one canonical model-visible request.

        The default path is intentionally strict and backwards compatible. It
        accepts only requests that can be represented losslessly by the legacy
        target-only matrix contract. Covariates, static features, or unavailable
        history therefore continue to fail closed unless an adapter explicitly
        overrides this method and handles those semantics itself.
        """

        if not isinstance(request, ForecastRequest):
            raise TypeError("request must be a ForecastRequest.")
        X = request.legacy_target_matrix()
        return self.forecast(
            X=X,
            quantiles=list(request.quantiles),
            pred_len=request.horizon,
        )

    @abstractmethod
    def forecast(
        self,
        X: np.ndarray,
        quantiles: list[float],
        pred_len: int,
    ) -> ForecastResult:
        """Forecast future values from the legacy ``X[T, F]`` matrix contract.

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
            point: [H, F]
            quantiles: [Q, H, F]
            point_kind: semantic source of the point forecast.
        """
        pass
