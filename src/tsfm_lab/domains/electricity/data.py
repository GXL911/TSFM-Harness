from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np
import pandas as pd
from pandas.tseries.frequencies import to_offset

from tsfm_lab._internal.canonical import (
    canonical_json,
    fingerprint_json,
    validate_sha256_hex,
)
from tsfm_lab.data.dataset import ForecastDataset, SeriesKey
from tsfm_lab.tasks.dataset import DatasetSpec

_ELECTRICITY_DATASET_SCHEMA_VERSION = 1


def _normalize_version(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("normalization_version must be a non-empty string.")
    return value.strip()


def _normalize_digests(values: tuple[str, ...], *, label: str) -> tuple[str, ...]:
    digests = tuple(sorted(set(values)))
    for digest in digests:
        validate_sha256_hex(digest, label=label)
    return digests


def _canonical_scalar(value: object) -> object:
    """Encode one normalized table scalar without depending on Pandas file bytes."""

    if value is None or value is pd.NA or value is pd.NaT:
        return {"kind": "null"}
    if isinstance(value, (pd.Timestamp, np.datetime64, datetime)):
        timestamp = pd.Timestamp(value)
        if pd.isna(timestamp):
            return {"kind": "null"}
        if timestamp.tzinfo is None:
            return {"kind": "timestamp_naive", "value": timestamp.isoformat()}
        return {
            "kind": "timestamp_utc",
            "value": timestamp.tz_convert("UTC").isoformat(),
        }
    if isinstance(value, date):
        return {"kind": "date", "value": value.isoformat()}
    if isinstance(value, (bool, np.bool_)):
        return {"kind": "bool", "value": bool(value)}
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return {"kind": "int", "value": int(value)}
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if np.isnan(number):
            return {"kind": "null"}
        if not np.isfinite(number):
            raise ValueError("normalized electricity data must not contain infinite values.")
        return {"kind": "float", "value": number.hex()}
    if isinstance(value, str):
        return {"kind": "str", "value": value}
    raise TypeError(
        "unsupported normalized electricity scalar type: "
        f"{type(value).__name__}."
    )


def _fixed_frequency_delta(frequency: str) -> pd.Timedelta:
    try:
        offset = to_offset(frequency)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid electricity dataset frequency: {frequency!r}.") from exc
    try:
        nanos = offset.nanos
    except ValueError as exc:
        raise ValueError(
            "electricity dataset frequency must be a fixed-duration offset."
        ) from exc
    if nanos <= 0:
        raise ValueError("electricity dataset frequency must be positive.")
    return pd.Timedelta(nanos, unit="ns")


@dataclass(frozen=True)
class ElectricityDatasetManifest:
    """Evidence binding DatasetSpec revision to all semantic input data assets."""

    dataset_id: str
    normalization_version: str
    content_sha256: str
    row_count: int
    columns: tuple[str, ...]
    source_artifact_digests: tuple[str, ...] = ()
    semantic_input_digests: tuple[str, ...] = ()
    schema_version: int = _ELECTRICITY_DATASET_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != _ELECTRICITY_DATASET_SCHEMA_VERSION:
            raise ValueError(
                "electricity dataset manifest schema_version must be "
                f"{_ELECTRICITY_DATASET_SCHEMA_VERSION}."
            )
        if not isinstance(self.dataset_id, str) or not self.dataset_id.strip():
            raise ValueError("dataset_id must be a non-empty string.")
        object.__setattr__(self, "dataset_id", self.dataset_id.strip())
        object.__setattr__(
            self,
            "normalization_version",
            _normalize_version(self.normalization_version),
        )
        validate_sha256_hex(self.content_sha256, label="content_sha256")
        if type(self.row_count) is not int or self.row_count < 1:
            raise ValueError("row_count must be a positive integer.")
        if not isinstance(self.columns, tuple) or not self.columns:
            raise ValueError("columns must be a non-empty tuple.")
        if not all(isinstance(column, str) and column for column in self.columns):
            raise TypeError("columns must contain non-empty strings.")
        if len(set(self.columns)) != len(self.columns):
            raise ValueError("columns must not contain duplicates.")

        object.__setattr__(
            self,
            "source_artifact_digests",
            _normalize_digests(
                self.source_artifact_digests,
                label="source_artifact_digest",
            ),
        )
        object.__setattr__(
            self,
            "semantic_input_digests",
            _normalize_digests(
                self.semantic_input_digests,
                label="semantic_input_digest",
            ),
        )

    @property
    def revision_sha256(self) -> str:
        """Digest the normalized table plus auxiliary normalized model-input assets."""

        return fingerprint_json(
            {
                "schema_version": self.schema_version,
                "normalization_version": self.normalization_version,
                "content_sha256": self.content_sha256,
                "semantic_input_digests": list(self.semantic_input_digests),
            }
        )

    @property
    def data_revision(self) -> str:
        return f"sha256:{self.revision_sha256}"

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "dataset_id": self.dataset_id,
            "normalization_version": self.normalization_version,
            "content_sha256": self.content_sha256,
            "revision_sha256": self.revision_sha256,
            "data_revision": self.data_revision,
            "row_count": self.row_count,
            "columns": list(self.columns),
            "source_artifact_digests": list(self.source_artifact_digests),
            "semantic_input_digests": list(self.semantic_input_digests),
        }


def electricity_dataset_content_fingerprint(
    dataset: ForecastDataset,
    *,
    normalization_version: str = "1",
) -> str:
    """Fingerprint normalized logical table contents, not Pandas/file serialization."""

    if not isinstance(dataset, ForecastDataset):
        raise TypeError("dataset must be a ForecastDataset.")
    normalization_version = _normalize_version(normalization_version)
    if not all(isinstance(column, str) and column for column in dataset.frame.columns):
        raise TypeError("normalized electricity frame columns must be non-empty strings.")

    columns = tuple(sorted(dataset.frame.columns))
    hasher = hashlib.sha256()
    header = {
        "schema_version": _ELECTRICITY_DATASET_SCHEMA_VERSION,
        "normalization_version": normalization_version,
        "columns": list(columns),
        "row_count": len(dataset.frame),
    }
    hasher.update(canonical_json(header).encode("utf-8"))
    hasher.update(b"\n")

    ordered = dataset.frame.loc[:, list(columns)]
    for row in ordered.itertuples(index=False, name=None):
        payload = [_canonical_scalar(value) for value in row]
        hasher.update(canonical_json(payload).encode("utf-8"))
        hasher.update(b"\n")
    return hasher.hexdigest()


def validate_electricity_time_grid(dataset: ForecastDataset) -> None:
    """Require a timezone-aware, contiguous fixed-duration delivery grid."""

    if not isinstance(dataset, ForecastDataset):
        raise TypeError("dataset must be a ForecastDataset.")
    spec = dataset.spec
    if spec.time_column is None:
        raise ValueError("electricity dataset requires DatasetSpec.time_column.")
    if spec.frequency is None:
        raise ValueError("electricity dataset requires DatasetSpec.frequency.")
    if spec.timezone is None:
        raise ValueError("electricity dataset requires DatasetSpec.timezone.")
    try:
        ZoneInfo(spec.timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"unknown electricity dataset timezone: {spec.timezone!r}.") from exc

    expected_delta = _fixed_frequency_delta(spec.frequency)
    for series_key in dataset.series_keys():
        series = dataset.series_frame(series_key)
        times = series[spec.time_column]
        if not isinstance(times.dtype, pd.DatetimeTZDtype):
            raise ValueError(
                "electricity time column must use timezone-aware datetime values "
                f"for series_key={series_key!r}."
            )
        utc_times = times.dt.tz_convert("UTC")
        deltas = utc_times.diff().iloc[1:]
        if not deltas.empty and not bool((deltas == expected_delta).all()):
            bad = deltas[deltas != expected_delta]
            first_index = bad.index[0]
            raise ValueError(
                "electricity delivery grid is not contiguous at fixed frequency "
                f"{spec.frequency!r} for series_key={series_key!r}; "
                f"first bad delta at frame index {first_index!r} is {bad.loc[first_index]}."
            )


def delivery_day_period_counts(
    dataset: ForecastDataset,
) -> dict[tuple[SeriesKey, str], int]:
    """Count delivery periods by series and local market day."""

    validate_electricity_time_grid(dataset)
    spec = dataset.spec
    assert spec.time_column is not None
    assert spec.timezone is not None

    counts: dict[tuple[SeriesKey, str], int] = {}
    for series_key in dataset.series_keys():
        series = dataset.series_frame(series_key)
        local_days = (
            series[spec.time_column]
            .dt.tz_convert(ZoneInfo(spec.timezone))
            .dt.strftime("%Y-%m-%d")
        )
        for delivery_day, count in local_days.value_counts(sort=False).items():
            counts[(series_key, str(delivery_day))] = int(count)
    return counts


def build_electricity_dataset(
    spec: DatasetSpec,
    frame: pd.DataFrame,
    *,
    normalization_version: str = "1",
    source_artifact_digests: tuple[str, ...] = (),
    semantic_input_digests: tuple[str, ...] = (),
) -> tuple[ForecastDataset, ElectricityDatasetManifest]:
    """Bind all normalized semantic input assets to DatasetSpec.data_revision."""

    if not isinstance(spec, DatasetSpec):
        raise TypeError("spec must be a DatasetSpec.")
    normalization_version = _normalize_version(normalization_version)

    unbound = ForecastDataset(spec=spec, frame=frame)
    validate_electricity_time_grid(unbound)
    content_sha256 = electricity_dataset_content_fingerprint(
        unbound,
        normalization_version=normalization_version,
    )
    manifest = ElectricityDatasetManifest(
        dataset_id=spec.dataset_id,
        normalization_version=normalization_version,
        content_sha256=content_sha256,
        row_count=len(unbound.frame),
        columns=tuple(sorted(unbound.frame.columns)),
        source_artifact_digests=source_artifact_digests,
        semantic_input_digests=semantic_input_digests,
    )

    if spec.data_revision is not None and spec.data_revision != manifest.data_revision:
        raise ValueError(
            "declared DatasetSpec.data_revision does not match normalized electricity "
            "semantic input assets."
        )
    bound_spec = replace(spec, data_revision=manifest.data_revision)
    return ForecastDataset(spec=bound_spec, frame=unbound.frame), manifest


def validate_electricity_dataset_revision(
    dataset: ForecastDataset,
    *,
    normalization_version: str = "1",
    semantic_input_digests: tuple[str, ...] = (),
) -> str:
    """Recompute and verify one electricity dataset revision identity."""

    validate_electricity_time_grid(dataset)
    content_sha256 = electricity_dataset_content_fingerprint(
        dataset,
        normalization_version=normalization_version,
    )
    manifest = ElectricityDatasetManifest(
        dataset_id=dataset.spec.dataset_id,
        normalization_version=normalization_version,
        content_sha256=content_sha256,
        row_count=len(dataset.frame),
        columns=tuple(sorted(dataset.frame.columns)),
        semantic_input_digests=semantic_input_digests,
    )
    if dataset.spec.data_revision != manifest.data_revision:
        raise ValueError(
            "DatasetSpec.data_revision does not match normalized electricity "
            "semantic input assets."
        )
    return manifest.revision_sha256
