from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from tsfm_lab.tasks.dataset import DatasetSpec

SeriesKey = tuple[object, ...]


@dataclass
class ForecastDataset:
    """Canonical tabular dataset bound to one :class:`DatasetSpec`.

    This object is protocol truth, not model input. Rows must already be in
    chronological order within each series; the harness validates ordering but
    never silently sorts or imputes the source data.

    Multi-series row positions are indexed once after the dataset takes ownership
    of its frame. Repeated rolling-origin access therefore avoids rebuilding an
    O(N) boolean mask for every ``series_frame`` call while preserving the
    original row order and public semantics.
    """

    spec: DatasetSpec
    frame: pd.DataFrame
    _series_positions: dict[SeriesKey, tuple[int, ...]] = field(
        init=False,
        repr=False,
        default_factory=dict,
    )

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

        # Own a schema-preserving copy so caller mutation cannot alter the
        # canonical runtime object through the original DataFrame reference.
        self.frame = self.frame.copy()
        self._series_positions = self._build_series_positions()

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

    def _build_series_positions(self) -> dict[SeriesKey, tuple[int, ...]]:
        """Build one stable positional index for repeated panel-series access."""

        if not self.spec.series_id_columns:
            return {(): tuple(range(len(self.frame)))}

        positions: dict[SeriesKey, list[int]] = {}
        columns = list(self.spec.series_id_columns)
        for position, values in enumerate(
            self.frame.loc[:, columns].itertuples(index=False, name=None)
        ):
            key = tuple(values)
            positions.setdefault(key, []).append(position)
        return {key: tuple(rows) for key, rows in positions.items()}

    def series_keys(self) -> tuple[SeriesKey, ...]:
        """Return stable series keys in first-appearance order."""

        return tuple(self._series_positions)

    def series_frame(self, series_key: SeriesKey = ()) -> pd.DataFrame:
        """Return one series without reordering rows or rescanning the panel."""

        if not self.spec.series_id_columns:
            if series_key != ():
                raise KeyError(
                    f"single-series dataset only accepts series_key=(), got {series_key!r}."
                )
            return self.frame

        if len(series_key) != len(self.spec.series_id_columns):
            raise KeyError(
                f"series_key must contain {len(self.spec.series_id_columns)} values, "
                f"got {series_key!r}."
            )

        positions = self._series_positions.get(series_key)
        if positions is None:
            raise KeyError(f"unknown series_key={series_key!r}.")
        return self.frame.iloc[list(positions)]

    def series_length(self, series_key: SeriesKey = ()) -> int:
        """Return row count for one series."""

        if not self.spec.series_id_columns:
            if series_key != ():
                raise KeyError(
                    f"single-series dataset only accepts series_key=(), got {series_key!r}."
                )
            return len(self.frame)

        if len(series_key) != len(self.spec.series_id_columns):
            raise KeyError(
                f"series_key must contain {len(self.spec.series_id_columns)} values, "
                f"got {series_key!r}."
            )
        positions = self._series_positions.get(series_key)
        if positions is None:
            raise KeyError(f"unknown series_key={series_key!r}.")
        return len(positions)

    def static_values(self, series_key: SeriesKey = ()) -> dict[str, object]:
        """Return static feature values for one series."""

        series = self.series_frame(series_key)
        return {column: series.iloc[0][column] for column in self.spec.static_features}
