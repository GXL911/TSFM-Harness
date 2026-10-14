from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from tsfm_lab.data.dataset import ForecastDataset, SeriesKey
from tsfm_lab.tasks.availability import FeatureAvailabilityKind
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _require_numeric_finite(frame: pd.DataFrame, *, label: str) -> None:
    if frame.empty and len(frame.columns) > 0:
        raise ValueError(f"{label} must contain at least one row.")
    for column in frame.columns:
        values = pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=np.float64)
        if not np.isfinite(values).all():
            raise ValueError(f"{label}.{column} contains non-numeric, NaN, or Inf values.")


def _origin_timestamp(series: pd.DataFrame, task: ForecastTaskSpec, index: int) -> str | None:
    if task.dataset.time_column is None:
        return None
    raw = series.iloc[index][task.dataset.time_column]
    if hasattr(raw, "isoformat"):
        return str(raw.isoformat())
    return str(raw)


@dataclass
class ForecastWindow:
    """Canonical materialization of one task at one forecast origin.

    ``history`` contains time-varying model-side fields aligned to the context
    interval. Cells that are not legally observable at the origin are masked to
    NaN and marked ``False`` in ``history_available``. ``evaluation_target`` is
    retained only for scoring and must never be copied into a ForecastRequest.
    """

    task_fingerprint: str
    origin: ForecastOrigin
    series_key: SeriesKey
    context_bounds: tuple[int, int]
    target_bounds: tuple[int, int]
    history: pd.DataFrame
    history_available: pd.DataFrame
    future_known: pd.DataFrame
    static_features: dict[str, object]
    evaluation_target: pd.DataFrame

    def __post_init__(self) -> None:
        if not isinstance(self.task_fingerprint, str) or not self.task_fingerprint:
            raise ValueError("task_fingerprint must be a non-empty string.")
        if self.history.shape != self.history_available.shape:
            raise ValueError("history and history_available must have identical shape.")
        if tuple(self.history.columns) != tuple(self.history_available.columns):
            raise ValueError("history and history_available columns must match.")
        if not self.history.index.equals(self.history_available.index):
            raise ValueError("history and history_available indices must match.")
        if not all(pd.api.types.is_bool_dtype(dtype) for dtype in self.history_available.dtypes):
            raise TypeError("history_available columns must have boolean dtype.")

        context_start, context_end = self.context_bounds
        target_start, target_end = self.target_bounds
        if not (0 <= context_start < context_end == self.origin.target_start_index):
            raise ValueError("context_bounds must end exactly at the forecast origin.")
        if not (target_start == self.origin.target_start_index < target_end):
            raise ValueError("target_bounds must start exactly at the forecast origin.")

        context_rows = context_end - context_start
        horizon = target_end - target_start
        if len(self.history) != context_rows:
            raise ValueError("history row count must match context_bounds.")
        if len(self.future_known) != horizon:
            raise ValueError("future_known row count must match target horizon.")
        if len(self.evaluation_target) != horizon:
            raise ValueError("evaluation_target row count must match target horizon.")
        if not self.future_known.index.equals(self.evaluation_target.index):
            raise ValueError("future_known and evaluation_target indices must align.")


def materialize_window(
    dataset: ForecastDataset,
    task: ForecastTaskSpec,
    origin: ForecastOrigin,
    *,
    series_key: SeriesKey = (),
) -> ForecastWindow:
    """Materialize one leakage-safe canonical evaluation window."""

    if not isinstance(dataset, ForecastDataset):
        raise TypeError("dataset must be a ForecastDataset.")
    if not isinstance(task, ForecastTaskSpec):
        raise TypeError("task must be a ForecastTaskSpec.")
    if dataset.spec != task.dataset:
        raise ValueError("dataset.spec must exactly match task.dataset.")

    series = dataset.series_frame(series_key)
    total_length = len(series)
    task.validate_origin(origin, total_length=total_length)

    context_start, context_end = origin.context_bounds(task.context_length)
    target_start, target_end = origin.target_bounds(task.horizon)

    bound_timestamp = _origin_timestamp(series, task, target_start)
    if origin.timestamp is not None and origin.timestamp != bound_timestamp:
        raise ValueError(
            "origin timestamp does not match dataset target start: "
            f"origin={origin.timestamp!r}, dataset={bound_timestamp!r}."
        )
    bound_origin = ForecastOrigin(
        target_start_index=origin.target_start_index,
        timestamp=bound_timestamp,
        origin_id=origin.origin_id,
    )

    dynamic_columns = list(task.dataset.feature_columns)
    history_source = series.iloc[context_start:context_end].loc[:, dynamic_columns].copy()
    target = series.iloc[target_start:target_end].loc[:, list(task.dataset.target_columns)].copy()
    future_known = series.iloc[target_start:target_end].loc[
        :, list(task.dataset.future_covariates)
    ].copy()

    _require_numeric_finite(history_source, label="history")
    _require_numeric_finite(target, label="evaluation_target")
    if task.dataset.future_covariates:
        _require_numeric_finite(future_known, label="future_known")

    history = history_source.copy()
    available = pd.DataFrame(True, index=history.index, columns=history.columns, dtype=bool)

    for column in dynamic_columns:
        rule = task.availability.rule_for(column)
        if rule.kind is FeatureAvailabilityKind.STATIC:
            raise ValueError(f"dynamic column {column!r} cannot use STATIC availability.")
        lag = rule.publication_lag_steps
        if lag > 0:
            unavailable_rows = min(lag, len(history))
            unavailable_index = history.index[-unavailable_rows:]
            available.loc[unavailable_index, column] = False
            history.loc[unavailable_index, column] = np.nan

    return ForecastWindow(
        task_fingerprint=task.fingerprint(),
        origin=bound_origin,
        series_key=series_key,
        context_bounds=(context_start, context_end),
        target_bounds=(target_start, target_end),
        history=history,
        history_available=available,
        future_known=future_known,
        static_features=dataset.static_values(series_key),
        evaluation_target=target,
    )
