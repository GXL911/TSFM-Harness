from abc import ABC, abstractmethod

import numpy as np

from tsfm_lab.core.result import ForecastResult


class BaseZeroShotForecaster(ABC):
    model_name: str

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
            mean: [H, F]
            quantiles: [Q, H, F]
        """
        pass
