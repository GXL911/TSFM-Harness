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
    """Self-describing, model-legal execution request.

    Ground-truth future targets are deliberately absent. The request embeds the
    feature-role contract needed by an execution worker so adapters do not need
    access to the full TaskSpec just to understand the payload.
    """

    task_fingerprint: str
    origin: ForecastOrigin
    series_key: SeriesKey
    horizon: int
    quantiles: tuple[float, ...]
    frequency: str | None
    target_columns: tuple[str, ...]
    past_covariates: tuple[str, ...]
    future_covariates: tuple[str, ...]
    static_feature_names: tuple[str, ...]
    history: pd.DataFrame
    history_available: pd.DataFrame
    future_known: pd.DataFrame
    static_features: dict[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.task_fingerprint, str) or not self.task_fingerprint:
            raise ValueError("task_fingerprint must be a non-empty string.")
        if type(self.horizon) is not int or self.horizon < 1:
            raise ValueError("horizon must be a positive integer.")
        if self.frequency is not None and (
            not isinstance(self.frequency, str) or not self.frequency.strip()
        ):
            raise ValueError("frequency must be None or a non-empty string.")

        quantiles = tuple(float(q) for q in self.quantiles)
        if tuple(sorted(set(quantiles))) != quantiles:
            raise ValueError("quantiles must be sorted and unique.")
        if any(not 0.0 < q < 1.0 for q in quantiles):
            raise ValueError("quantiles must lie strictly inside (0, 1).")
        self.quantiles = quantiles

        if not self.target_columns:
            raise ValueError("target_columns must be non-empty.")
        if not len(self.history):
            raise ValueError("history must contain at least one row.")

        if self.history.shape != self.history_available.shape:
            raise ValueError("history and history_available must have identical shape.")
        if tuple(self.history.columns) != tuple(self.history_available.columns):
            raise ValueError("history and history_available columns must match.")
        if not self.history.index.equals(self.history_available.index):
            raise ValueError("history and history_available indexes must match.")
        if not all(pd.api.types.is_bool_dtype(dtype) for dtype in self.history_available.dtypes):
            raise TypeError("history_available columns must have boolean dtype.")

        expected_history = self.target_columns + self.past_covariates + self.future_covariates
        if tuple(self.history.columns) != expected_history:
            raise ValueError(
                "history columns must equal target + past_covariates + future_covariates."
            )
        if tuple(self.future_known.columns) != self.future_covariates:
            raise ValueError("future_known columns must equal future_covariates.")
        if len(self.future_known) != self.horizon:
            raise ValueError("future_known must preserve exactly horizon rows, even with zero columns.")
        if set(self.static_features) != set(self.static_feature_names):
            raise ValueError("static_features keys must equal static_feature_names.")

        role_groups = (
            self.target_columns,
            self.past_covariates,
            self.future_covariates,
            self.static_feature_names,
        )
        all_names = tuple(name for group in role_groups for name in group)
        if not all(isinstance(name, str) and name.strip() for name in all_names):
            raise ValueError("feature roles must contain non-empty string names.")
        if len(set(all_names)) != len(all_names):
            raise ValueError("feature roles must not overlap inside ForecastRequest.")

    def legacy_target_matrix(self) -> np.ndarray:
        """Project to the legacy finite ``X[T,F]`` adapter contract.

        This compatibility path is intentionally strict: it is only valid for
        target-only tasks with no covariates/static fields and no unavailable
        history cells. It therefore cannot silently discard newer protocol
        semantics.
        """

        if self.past_covariates:
            raise ValueError("legacy matrix projection cannot discard past covariates.")
        if self.future_covariates:
            raise ValueError("legacy matrix projection cannot discard future covariates.")
        if self.static_feature_names:
            raise ValueError("legacy matrix projection cannot discard static features.")
        if not self.history_available.to_numpy(dtype=bool).all():
            raise ValueError("legacy matrix projection requires fully available history.")
        if tuple(self.history.columns) != self.target_columns:
            raise ValueError(
                "legacy matrix projection requires history columns to equal target_columns."
            )

        values = self.history.loc[:, list(self.target_columns)].to_numpy(
            dtype=np.float32,
            copy=True,
        )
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
        target_columns=task.dataset.target_columns,
        past_covariates=task.dataset.past_covariates,
        future_covariates=task.dataset.future_covariates,
        static_feature_names=task.dataset.static_features,
        history=window.history.copy(),
        history_available=window.history_available.copy(),
        future_known=window.future_known.copy(),
        static_features=dict(window.static_features),
    )
