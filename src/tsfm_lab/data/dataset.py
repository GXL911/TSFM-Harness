from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from tsfm_lab.tasks.dataset import DatasetSpec


SeriesKey = tuple[Any, ...]


@dataclass
class ForecastDataset:
    """Canonical tabular dataset bound to one :class:`DatasetSpec`.

    This object is protocol truth, not model input. Rows must already be in
    chronological order within each series; the harness validates ordering but
    never silently sorts or imputes the source data.
    """

    spec: DatasetSpec
    frame: pd.DataFrame

    def __post_init__(self) -> None:
        if not isinstance(self.spec, DatasetSpec):
            raise TypeError("spec must be a DatasetSpec.")
        if not isinstance(self.frame, pd.DataFrame):
            raise TypeError("frame must be a pandas DataFrame.")
        if self.frame.empty:
            raise ValueError("frame must contain at least one row.")
        if self.frame.columns.has_duplicates:
            raise ValueError("frame must not contain duplicate column names.")

        required = set(self.spec.feature_columns + self.spec.static_features)
        required.update(self.spec.series_id_columns)
        if self.spec.time_column is not None:
            required.add(self.spec.time_column)
        missing = sorted(required - set(self.frame.columns))
        if missing:
            raise ValueError(f"frame is missing required columns: {missing}.")

        # Own a shallow schema-preserving copy so caller column insertion or
        # deletion cannot mutate the canonical runtime object by alias.
        self.frame = self.frame.copy()

        for key in self.series_keys():
            series = self.series_frame(key)
            if self.spec.time_column is not None:
                times = series[self.spec.time_column]
                if times.isna().any():
                    raise ValueError(
                        f"time column {self.spec.time_column!r} contains missing values "
                        f"for series_key={key!r}."
                    )
                if times.duplicated().any():
                    raise ValueError(
                        f"time column {self.spec.time_column!r} contains duplicates "
                        f"for series_key={key!r}."
                    )
                if not times.is_monotonic_increasing:
                    raise ValueError(
                        f"rows must be chronologically ordered for series_key={key!r}."
                    )

            for column in self.spec.static_features:
                if series[column].nunique(dropna=False) != 1:
                    raise ValueError(
                        f"static feature {column!r} must be constant within "
                        f"series_key={key!r}."
                    )

    def series_keys(self) -> tuple[SeriesKey, ...]:
        """Return stable series keys in first-appearance order."""

        if not self.spec.series_id_columns:
            return ((),)

        keys: list[SeriesKey] = []
        seen: set[SeriesKey] = set()
        columns = list(self.spec.series_id_columns)
        for values in self.frame.loc[:, columns].itertuples(index=False, name=None):
            key = tuple(values)
            if key not in seen:
                seen.add(key)
                keys.append(key)
        return tuple(keys)

    def series_frame(self, series_key: SeriesKey = ()) -> pd.DataFrame:
        """Return one series without reordering rows."""

        if not self.spec.series_id_columns:
            if series_key not in ((), None):
                raise KeyError(f"single-series dataset only accepts series_key=(), got {series_key!r}.")
            return self.frame

        if len(series_key) != len(self.spec.series_id_columns):
            raise KeyError(
                f"series_key must contain {len(self.spec.series_id_columns)} values, "
                f"got {series_key!r}."
            )

        mask = pd.Series(True, index=self.frame.index)
        for column, value in zip(self.spec.series_id_columns, series_key):
            mask &= self.frame[column].eq(value)
        result = self.frame.loc[mask]
        if result.empty:
            raise KeyError(f"unknown series_key={series_key!r}.")
        return result

    def series_length(self, series_key: SeriesKey = ()) -> int:
        """Return row count for one series."""

        return len(self.series_frame(series_key))

    def static_values(self, series_key: SeriesKey = ()) -> dict[str, Any]:
        """Return static feature values for one series."""

        series = self.series_frame(series_key)
        return {column: series.iloc[0][column] for column in self.spec.static_features}
