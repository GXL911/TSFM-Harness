from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from tsfm_lab.evaluation.aggregation import AggregateRecord
from tsfm_lab.evaluation.records import MetricRecord

EVALUATION_EVIDENCE_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class EvaluationEvidence:
    """Deterministic evidence projection over metric and aggregate records."""

    run_id: str
    metric_records: tuple[MetricRecord, ...]
    aggregate_records: tuple[AggregateRecord, ...] = ()
    evidence_id: str = field(init=False)
    schema_version: int = EVALUATION_EVIDENCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != EVALUATION_EVIDENCE_SCHEMA_VERSION:
            raise ValueError(
                f"schema_version must be {EVALUATION_EVIDENCE_SCHEMA_VERSION}."
            )
        if not isinstance(self.run_id, str) or not self.run_id:
            raise ValueError("run_id must be a non-empty string.")
        if not self.metric_records:
            raise ValueError("metric_records must contain at least one record.")
        if not all(isinstance(record, MetricRecord) for record in self.metric_records):
            raise TypeError("metric_records must contain only MetricRecord objects.")
        if not all(
            isinstance(record, AggregateRecord) for record in self.aggregate_records
        ):
            raise TypeError(
                "aggregate_records must contain only AggregateRecord objects."
            )
        if any(record.run_id != self.run_id for record in self.metric_records):
            raise ValueError("all metric records must belong to evidence run_id.")

        metric_ids = {record.record_id for record in self.metric_records}
        for aggregate in self.aggregate_records:
            missing = set(aggregate.contributing_record_ids) - metric_ids
            if missing:
                raise ValueError(
                    "aggregate references metric records not present in evidence: "
                    f"{sorted(missing)}."
                )

        object.__setattr__(
            self,
            "metric_records",
            tuple(sorted(self.metric_records, key=lambda record: record.record_id)),
        )
        object.__setattr__(
            self,
            "aggregate_records",
            tuple(
                sorted(self.aggregate_records, key=lambda record: record.aggregate_id)
            ),
        )
        object.__setattr__(self, "evidence_id", self.compute_evidence_id())

    def identity_payload(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "metric_records": [record.to_dict() for record in self.metric_records],
            "aggregate_records": [
                record.to_dict() for record in self.aggregate_records
            ],
        }

    def to_bytes(self) -> bytes:
        return json.dumps(
            self.identity_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")

    def compute_evidence_id(self) -> str:
        return hashlib.sha256(self.to_bytes()).hexdigest()

    def to_dict(self) -> dict[str, object]:
        return {**self.identity_payload(), "evidence_id": self.evidence_id}
