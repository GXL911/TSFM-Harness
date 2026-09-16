from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from tsfm_lab.data.dataset import SeriesKey
from tsfm_lab.protocol.window import ForecastWindow
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


@dataclass
class ForecastRequest:
    """Canonical model-legal request produced from a ForecastWindow.

    Ground-truth future targets are deliberately absent. Adapters may project
    this request into backend-native tensors/tables but must not change origin,
    horizon, feature roles, or information availability.
    """

    task_fingerprint: str
    origin: ForecastOrigin
    series_key: SeriesKey
    horizon: int
    quantiles: tuple[float, ...]
    frequency: str | None
    history: pd.DataFrame
    history_available: pd.DataFrame
    future_known: pd.DataFrame
    static_features: dict[str, object]

    def __post_init__(self) -> None:
        if self.history.shape != self.history_available.shape:
            raise ValueError("history and history_available must have identical shape.")
        if tuple(self.history.columns) != tuple(self.history_available.columns):
            raise ValueError("history and history_available columns must match.")
        if len(self.future_known) not in (0, self.horizon):
            raise ValueError("future_known must be empty or contain exactly horizon rows.")

    def legacy_target_matrix(self, task: ForecastTaskSpec) -> np.ndarray:
        """Project a request to the legacy finite ``X[T,F]`` adapter contract.

        This compatibility path is intentionally strict: it is only valid for
        target-only tasks with no covariates/static fields and no unavailable
        history cells. It therefore cannot silently discard newer protocol
        semantics.
        """

        if task.fingerprint() != self.task_fingerprint:
            raise ValueError("task fingerprint does not match request.")
        if task.dataset.past_covariates:
            raise ValueError("legacy matrix projection cannot discard past covariates.")
        if task.dataset.future_covariates:
            raise ValueError("legacy matrix projection cannot discard future covariates.")
        if task.dataset.static_features:
            raise ValueError("legacy matrix projection cannot discard static features.")
        if not self.history_available.to_numpy(dtype=bool).all():
            raise ValueError("legacy matrix projection requires fully available history.")

        target_columns = list(task.dataset.target_columns)
        if tuple(self.history.columns) != task.dataset.target_columns:
            raise ValueError(
                "legacy matrix projection requires history columns to equal target_columns."
            )
        values = self.history.loc[:, target_columns].to_numpy(dtype=np.float32, copy=True)
        if not np.isfinite(values).all():
            raise ValueError("legacy matrix projection requires finite history values.")
        return np.ascontiguousarray(values)


def build_forecast_request(
    window: ForecastWindow,
    task: ForecastTaskSpec,
) -> ForecastRequest:
    """Drop evaluation-only truth and build the model-visible protocol request."""

    if not isinstance(window, ForecastWindow):
        raise TypeError("window must be a ForecastWindow.")
    if not isinstance(task, ForecastTaskSpec):
        raise TypeError("task must be a ForecastTaskSpec.")
    if window.task_fingerprint != task.fingerprint():
        raise ValueError("window task fingerprint does not match task.")

    return ForecastRequest(
        task_fingerprint=window.task_fingerprint,
        origin=window.origin,
        series_key=window.series_key,
        horizon=task.horizon,
        quantiles=task.quantiles,
        frequency=task.dataset.frequency,
        history=window.history.copy(),
        history_available=window.history_available.copy(),
        future_known=window.future_known.copy(),
        static_features=dict(window.static_features),
    )
