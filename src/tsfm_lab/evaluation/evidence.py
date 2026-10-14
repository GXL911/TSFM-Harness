from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from tsfm_lab.evaluation.aggregation import (
    AggregateRecord,
    AggregationMode,
    aggregate_metric_records,
)
from tsfm_lab.evaluation.plan import EvaluationPlan
from tsfm_lab.evaluation.records import MetricRecord, MetricStatus

EVALUATION_EVIDENCE_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class EvaluationEvidence:
    """Deterministic evidence projection over one explicit evaluation plan."""

    run_id: str
    plan: EvaluationPlan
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
        if not isinstance(self.plan, EvaluationPlan):
            raise TypeError("plan must be an EvaluationPlan.")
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

        plan_metric_fingerprints = {metric.fingerprint() for metric in self.plan.metrics}
        unexpected = sorted(
            {
                record.metric_spec_fingerprint
                for record in self.metric_records
                if record.metric_spec_fingerprint not in plan_metric_fingerprints
            }
        )
        if unexpected:
            raise ValueError(
                "metric records contain specs not present in evaluation plan: "
                f"{unexpected}."
            )

        metric_ids = {record.record_id for record in self.metric_records}
        for aggregate in self.aggregate_records:
            if aggregate.metric_spec_fingerprint not in plan_metric_fingerprints:
                raise ValueError("aggregate metric spec is not present in evaluation plan.")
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

    @property
    def plan_fingerprint(self) -> str:
        return self.plan.fingerprint()

    def identity_payload(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "evaluation_plan": self.plan.identity_payload(),
            "evaluation_plan_fingerprint": self.plan_fingerprint,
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


def build_evaluation_evidence(
    run_id: str,
    plan: EvaluationPlan,
    metric_records: tuple[MetricRecord, ...],
    *,
    aggregation_modes: tuple[AggregationMode, ...] = (AggregationMode.MICRO,),
) -> EvaluationEvidence:
    """Build deterministic evidence and aggregate only explicitly computed metrics."""

    if not isinstance(plan, EvaluationPlan):
        raise TypeError("plan must be an EvaluationPlan.")
    if not isinstance(metric_records, tuple) or not metric_records:
        raise ValueError("metric_records must be a non-empty tuple.")
    if not all(isinstance(record, MetricRecord) for record in metric_records):
        raise TypeError("metric_records must contain only MetricRecord objects.")

    computed = tuple(
        record for record in metric_records if record.status is MetricStatus.COMPUTED
    )
    aggregates: list[AggregateRecord] = []
    for mode in aggregation_modes:
        mode = AggregationMode(mode)
        if computed:
            aggregates.extend(aggregate_metric_records(computed, mode=mode))

    return EvaluationEvidence(
        run_id=run_id,
        plan=plan,
        metric_records=metric_records,
        aggregate_records=tuple(aggregates),
    )
