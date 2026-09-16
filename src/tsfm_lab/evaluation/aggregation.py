from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable

import numpy as np

from tsfm_lab.evaluation.records import (
    MetricFamily,
    MetricRecord,
    MetricStatus,
    ReductionKind,
    finalize_reduction,
)

AGGREGATE_RECORD_SCHEMA_VERSION = 1


class AggregationMode(str, Enum):
    MICRO = "micro"
    MACRO = "macro"


def _canonical_json(raw: dict[str, Any]) -> str:
    return json.dumps(
        raw,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _field_value(record: MetricRecord, field_name: str) -> Any:
    if field_name == "family":
        return record.family.value
    if field_name == "status":
        return record.status.value
    if field_name == "reduction":
        return record.reduction.value
    if field_name == "series_key":
        return list(record.series_key)
    if field_name == "origin_id":
        return record.origin.origin_id
    if field_name == "origin_index":
        return record.origin.target_start_index
    if field_name == "origin_timestamp":
        return record.origin.timestamp
    if not hasattr(record, field_name):
        raise ValueError(f"unsupported group_by field: {field_name!r}.")
    value = getattr(record, field_name)
    if isinstance(value, Enum):
        return value.value
    return value


@dataclass(frozen=True)
class AggregateRecord:
    """One reproducible aggregation over a named set of computed MetricRecords."""

    metric_name: str
    metric_version: str
    family: MetricFamily
    mode: AggregationMode
    source_reduction: ReductionKind
    value: float
    total: float
    count: int
    dimensions: dict[str, Any]
    group_by: tuple[str, ...]
    group_values: dict[str, Any]
    contributing_record_ids: tuple[str, ...]
    aggregate_id: str = field(init=False)
    schema_version: int = AGGREGATE_RECORD_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != AGGREGATE_RECORD_SCHEMA_VERSION:
            raise ValueError(
                f"schema_version must be {AGGREGATE_RECORD_SCHEMA_VERSION}."
            )
        if not isinstance(self.metric_name, str) or not self.metric_name:
            raise ValueError("metric_name must be a non-empty string.")
        if not isinstance(self.metric_version, str) or not self.metric_version:
            raise ValueError("metric_version must be a non-empty string.")
        object.__setattr__(self, "family", MetricFamily(self.family))
        object.__setattr__(self, "mode", AggregationMode(self.mode))
        object.__setattr__(self, "source_reduction", ReductionKind(self.source_reduction))
        if not np.isfinite(self.value) or not np.isfinite(self.total):
            raise ValueError("aggregate value and total must be finite.")
        if type(self.count) is not int or self.count < 1:
            raise ValueError("aggregate count must be a positive integer.")
        if not self.contributing_record_ids:
            raise ValueError("aggregate must contain at least one contributing record.")
        canonical_dimensions = json.loads(_canonical_json(self.dimensions))
        canonical_group_values = json.loads(_canonical_json(self.group_values))
        object.__setattr__(self, "dimensions", canonical_dimensions)
        object.__setattr__(self, "group_values", canonical_group_values)
        object.__setattr__(
            self,
            "contributing_record_ids",
            tuple(sorted(self.contributing_record_ids)),
        )
        object.__setattr__(self, "aggregate_id", self.compute_aggregate_id())

    def identity_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "metric_name": self.metric_name,
            "metric_version": self.metric_version,
            "family": self.family.value,
            "mode": self.mode.value,
            "source_reduction": self.source_reduction.value,
            "value": float(self.value),
            "total": float(self.total),
            "count": self.count,
            "dimensions": self.dimensions,
            "group_by": list(self.group_by),
            "group_values": self.group_values,
            "contributing_record_ids": list(self.contributing_record_ids),
        }

    def compute_aggregate_id(self) -> str:
        return hashlib.sha256(
            _canonical_json(self.identity_payload()).encode("utf-8")
        ).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {**self.identity_payload(), "aggregate_id": self.aggregate_id}


def _require_computed(records: list[MetricRecord]) -> None:
    noncomputed = [
        (record.record_id, record.status.value)
        for record in records
        if record.status is not MetricStatus.COMPUTED
    ]
    if noncomputed:
        raise ValueError(
            "aggregation requires only computed MetricRecords; "
            "filter non-computed evidence explicitly before aggregation: "
            f"{noncomputed}."
        )


def _aggregate_group(
    records: list[MetricRecord],
    *,
    mode: AggregationMode,
    group_by: tuple[str, ...],
    group_values: dict[str, Any],
) -> AggregateRecord:
    _require_computed(records)
    first = records[0]
    for record in records[1:]:
        if record.metric_name != first.metric_name:
            raise ValueError("cannot aggregate different metric names in one group.")
        if record.metric_version != first.metric_version:
            raise ValueError("cannot aggregate different metric versions in one group.")
        if record.family is not first.family:
            raise ValueError("cannot aggregate different metric families in one group.")
        if record.reduction is not first.reduction:
            raise ValueError("cannot aggregate different reduction semantics in one group.")
        if record.dimensions != first.dimensions:
            raise ValueError("cannot aggregate records with different metric dimensions.")

    totals = [record.total for record in records]
    values = [record.value for record in records]
    if any(total is None for total in totals) or any(value is None for value in values):
        raise RuntimeError("computed metric record is missing numeric sufficient statistics.")

    if mode is AggregationMode.MICRO:
        if first.reduction is ReductionKind.NONE:
            raise ValueError("micro aggregation requires reducible sufficient statistics.")
        total = float(sum(float(item) for item in totals if item is not None))
        count = int(sum(record.count for record in records))
        value = finalize_reduction(first.reduction, total=total, count=count)
    else:
        total = float(sum(float(item) for item in values if item is not None))
        count = len(records)
        value = total / count

    return AggregateRecord(
        metric_name=first.metric_name,
        metric_version=first.metric_version,
        family=first.family,
        mode=mode,
        source_reduction=first.reduction,
        value=float(value),
        total=total,
        count=count,
        dimensions=first.dimensions,
        group_by=group_by,
        group_values=group_values,
        contributing_record_ids=tuple(record.record_id for record in records),
    )


def aggregate_metric_records(
    records: Iterable[MetricRecord],
    *,
    group_by: tuple[str, ...] = (
        "run_id",
        "task_fingerprint",
        "model_route_fingerprint",
        "metric_name",
        "metric_version",
    ),
    mode: AggregationMode = AggregationMode.MICRO,
) -> tuple[AggregateRecord, ...]:
    """Aggregate computed metric facts while retaining explicit grouping identity."""

    mode = AggregationMode(mode)
    records_list = list(records)
    if not records_list:
        return ()
    if not group_by:
        raise ValueError("group_by must contain at least one field.")

    grouped: dict[str, tuple[dict[str, Any], list[MetricRecord]]] = {}
    for record in records_list:
        if not isinstance(record, MetricRecord):
            raise TypeError("records must contain only MetricRecord objects.")
        group_values = {field: _field_value(record, field) for field in group_by}
        group_key = _canonical_json(group_values)
        if group_key not in grouped:
            grouped[group_key] = (group_values, [])
        grouped[group_key][1].append(record)

    aggregates = [
        _aggregate_group(
            grouped_records,
            mode=mode,
            group_by=group_by,
            group_values=group_values,
        )
        for group_values, grouped_records in grouped.values()
    ]
    return tuple(sorted(aggregates, key=lambda record: record.aggregate_id))
