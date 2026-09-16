from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from tsfm_lab.benchmark.control import ExperimentPlan
from tsfm_lab.evaluation.evidence import EvaluationEvidence
from tsfm_lab.evaluation.records import MetricStatus
from tsfm_lab.runtime.state import JobStatus


def _canonical_json(raw: dict[str, Any]) -> str:
    return json.dumps(
        raw,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _fingerprint(raw: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(raw).encode("utf-8")).hexdigest()


class CellResolutionStatus(str, Enum):
    MISSING = "missing"
    EXECUTION_INCOMPLETE = "execution_incomplete"
    COMMITTED_UNEVALUATED = "committed_unevaluated"
    EVALUATED = "evaluated"


@dataclass(frozen=True)
class VerificationEvidenceRef:
    """Reference to non-score verification evidence used by acceptance policy."""

    evidence_kind: str
    evidence_id: str
    status: str

    def __post_init__(self) -> None:
        if not isinstance(self.evidence_kind, str) or not self.evidence_kind.strip():
            raise ValueError("evidence_kind must be a non-empty string.")
        if not isinstance(self.evidence_id, str) or not self.evidence_id.strip():
            raise ValueError("evidence_id must be a non-empty string.")
        if self.status not in {"passed", "failed", "not_run"}:
            raise ValueError("verification evidence status must be passed/failed/not_run.")
        object.__setattr__(self, "evidence_kind", self.evidence_kind.strip())
        object.__setattr__(self, "evidence_id", self.evidence_id.strip())

    def to_dict(self) -> dict[str, str]:
        return {
            "evidence_kind": self.evidence_kind,
            "evidence_id": self.evidence_id,
            "status": self.status,
        }


@dataclass(frozen=True)
class CellObservation:
    """Transient binding of one planned cell to observed lower-layer truth."""

    run_id: str
    job_id: str
    job_status: JobStatus
    evaluation_evidence: EvaluationEvidence | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id:
            raise ValueError("run_id must be a non-empty string.")
        if not isinstance(self.job_id, str) or not self.job_id:
            raise ValueError("job_id must be a non-empty string.")
        object.__setattr__(self, "job_status", JobStatus(self.job_status))
        if self.evaluation_evidence is not None and not isinstance(
            self.evaluation_evidence, EvaluationEvidence
        ):
            raise TypeError("evaluation_evidence must be None or EvaluationEvidence.")
        if (
            self.evaluation_evidence is not None
            and self.evaluation_evidence.run_id != self.run_id
        ):
            raise ValueError("evaluation evidence run_id must match observation run_id.")


@dataclass(frozen=True)
class CellResolution:
    cell_id: str
    benchmark_case_id: str
    sut_id: str
    expected_job_id: str
    status: CellResolutionStatus
    run_id: str | None = None
    observed_job_id: str | None = None
    evaluation_evidence_id: str | None = None
    metric_statuses: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "status", CellResolutionStatus(self.status))
        object.__setattr__(self, "metric_statuses", tuple(sorted(self.metric_statuses)))

    def metric_status(self, metric_spec_fingerprint: str) -> MetricStatus | None:
        for fingerprint, status in self.metric_statuses:
            if fingerprint == metric_spec_fingerprint:
                return MetricStatus(status)
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "cell_id": self.cell_id,
            "benchmark_case_id": self.benchmark_case_id,
            "sut_id": self.sut_id,
            "expected_job_id": self.expected_job_id,
            "status": self.status.value,
            "run_id": self.run_id,
            "observed_job_id": self.observed_job_id,
            "evaluation_evidence_id": self.evaluation_evidence_id,
            "metric_statuses": [
                {"metric_spec_fingerprint": fingerprint, "status": status}
                for fingerprint, status in self.metric_statuses
            ],
        }


@dataclass(frozen=True)
class ExperimentEvidence:
    """Immutable experiment-level closure over execution/evaluation references."""

    benchmark_fingerprint: str
    experiment_fingerprint: str
    plan_fingerprint: str
    cell_resolutions: tuple[CellResolution, ...]
    verification_evidence: tuple[VerificationEvidenceRef, ...] = ()
    evidence_id: str = field(init=False)
    schema_version: int = 1

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ValueError("experiment evidence schema_version must be 1.")
        if not self.cell_resolutions:
            raise ValueError("cell_resolutions must be non-empty.")
        if len({item.cell_id for item in self.cell_resolutions}) != len(
            self.cell_resolutions
        ):
            raise ValueError("cell_resolutions must contain unique cell ids.")
        object.__setattr__(
            self,
            "cell_resolutions",
            tuple(sorted(self.cell_resolutions, key=lambda item: item.cell_id)),
        )
        object.__setattr__(
            self,
            "verification_evidence",
            tuple(
                sorted(
                    self.verification_evidence,
                    key=lambda item: (item.evidence_kind, item.evidence_id),
                )
            ),
        )
        object.__setattr__(self, "evidence_id", self.compute_evidence_id())

    @property
    def completeness_summary(self) -> dict[str, int]:
        return {
            status.value: sum(
                resolution.status is status for resolution in self.cell_resolutions
            )
            for status in CellResolutionStatus
        }

    def identity_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "benchmark_fingerprint": self.benchmark_fingerprint,
            "experiment_fingerprint": self.experiment_fingerprint,
            "plan_fingerprint": self.plan_fingerprint,
            "cell_resolutions": [item.to_dict() for item in self.cell_resolutions],
            "verification_evidence": [
                item.to_dict() for item in self.verification_evidence
            ],
            "completeness_summary": self.completeness_summary,
        }

    def to_bytes(self) -> bytes:
        return _canonical_json(self.identity_payload()).encode("utf-8")

    def compute_evidence_id(self) -> str:
        return hashlib.sha256(self.to_bytes()).hexdigest()


def resolve_experiment_evidence(
    plan: ExperimentPlan,
    observations_by_cell_id: dict[str, CellObservation],
    *,
    verification_evidence: tuple[VerificationEvidenceRef, ...] = (),
) -> ExperimentEvidence:
    """Resolve every expected cell without allowing missing rows to disappear."""

    if not isinstance(plan, ExperimentPlan):
        raise TypeError("plan must be an ExperimentPlan.")
    unknown = set(observations_by_cell_id) - {cell.cell_id for cell in plan.cells}
    if unknown:
        raise ValueError(f"observations contain unknown experiment cells: {sorted(unknown)}.")

    resolutions: list[CellResolution] = []
    for cell in plan.cells:
        observation = observations_by_cell_id.get(cell.cell_id)
        if observation is None:
            resolutions.append(
                CellResolution(
                    cell_id=cell.cell_id,
                    benchmark_case_id=cell.benchmark_case_id,
                    sut_id=cell.sut_id,
                    expected_job_id=cell.expected_job_id,
                    status=CellResolutionStatus.MISSING,
                )
            )
            continue
        if not isinstance(observation, CellObservation):
            raise TypeError("observation values must be CellObservation objects.")
        if observation.job_id != cell.expected_job_id:
            raise ValueError(
                f"cell {cell.cell_id!r} observed job_id does not match expected_job_id."
            )

        if observation.job_status is not JobStatus.COMMITTED:
            if observation.evaluation_evidence is not None:
                raise ValueError("uncommitted jobs cannot carry evaluation evidence.")
            resolutions.append(
                CellResolution(
                    cell_id=cell.cell_id,
                    benchmark_case_id=cell.benchmark_case_id,
                    sut_id=cell.sut_id,
                    expected_job_id=cell.expected_job_id,
                    status=CellResolutionStatus.EXECUTION_INCOMPLETE,
                    run_id=observation.run_id,
                    observed_job_id=observation.job_id,
                )
            )
            continue

        evidence = observation.evaluation_evidence
        if evidence is None:
            resolutions.append(
                CellResolution(
                    cell_id=cell.cell_id,
                    benchmark_case_id=cell.benchmark_case_id,
                    sut_id=cell.sut_id,
                    expected_job_id=cell.expected_job_id,
                    status=CellResolutionStatus.COMMITTED_UNEVALUATED,
                    run_id=observation.run_id,
                    observed_job_id=observation.job_id,
                )
            )
            continue

        case = plan.experiment.benchmark.case_by_id(cell.benchmark_case_id)
        if evidence.plan_fingerprint != case.evaluation_plan_fingerprint:
            raise ValueError("evaluation evidence plan does not match benchmark case.")
        records = tuple(
            record for record in evidence.metric_records if record.job_id == cell.expected_job_id
        )
        if not records:
            raise ValueError("evaluation evidence contains no metric records for expected job.")
        by_spec = {record.metric_spec_fingerprint: record for record in records}
        expected_specs = {
            metric.fingerprint() for metric in case.evaluation_plan.metrics
        }
        if set(by_spec) != expected_specs:
            raise ValueError(
                "evaluation evidence must contain exactly one record per benchmark metric spec."
            )
        resolutions.append(
            CellResolution(
                cell_id=cell.cell_id,
                benchmark_case_id=cell.benchmark_case_id,
                sut_id=cell.sut_id,
                expected_job_id=cell.expected_job_id,
                status=CellResolutionStatus.EVALUATED,
                run_id=observation.run_id,
                observed_job_id=observation.job_id,
                evaluation_evidence_id=evidence.evidence_id,
                metric_statuses=tuple(
                    sorted(
                        (
                            fingerprint,
                            record.status.value,
                        )
                        for fingerprint, record in by_spec.items()
                    )
                ),
            )
        )

    return ExperimentEvidence(
        benchmark_fingerprint=plan.benchmark_fingerprint,
        experiment_fingerprint=plan.experiment_fingerprint,
        plan_fingerprint=plan.plan_fingerprint,
        cell_resolutions=tuple(resolutions),
        verification_evidence=verification_evidence,
    )


@dataclass(frozen=True)
class AcceptancePolicy:
    """Versioned acceptance rules over immutable experiment evidence."""

    policy_name: str = "strict"
    version: str = "1"
    require_all_cells_evaluated: bool = True
    require_required_metrics_computed: bool = True
    required_verification_kinds: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.policy_name, str) or not self.policy_name.strip():
            raise ValueError("policy_name must be a non-empty string.")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("version must be a non-empty string.")
        if not all(
            isinstance(kind, str) and kind.strip()
            for kind in self.required_verification_kinds
        ):
            raise TypeError("required_verification_kinds must contain non-empty strings.")
        object.__setattr__(self, "policy_name", self.policy_name.strip())
        object.__setattr__(self, "version", self.version.strip())
        object.__setattr__(
            self,
            "required_verification_kinds",
            tuple(sorted(set(self.required_verification_kinds))),
        )

    def identity_payload(self) -> dict[str, Any]:
        return {
            "policy_name": self.policy_name,
            "version": self.version,
            "require_all_cells_evaluated": self.require_all_cells_evaluated,
            "require_required_metrics_computed": self.require_required_metrics_computed,
            "required_verification_kinds": list(self.required_verification_kinds),
        }

    def fingerprint(self) -> str:
        return _fingerprint(self.identity_payload())


class AcceptanceStatus(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True)
class AcceptanceReport:
    experiment_evidence_id: str
    acceptance_policy_fingerprint: str
    status: AcceptanceStatus
    checks: tuple[tuple[str, bool], ...]
    reasons: tuple[str, ...]
    report_id: str = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "status", AcceptanceStatus(self.status))
        object.__setattr__(self, "checks", tuple(sorted(self.checks)))
        object.__setattr__(self, "reasons", tuple(sorted(self.reasons)))
        object.__setattr__(self, "report_id", _fingerprint(self.identity_payload()))

    def identity_payload(self) -> dict[str, Any]:
        return {
            "experiment_evidence_id": self.experiment_evidence_id,
            "acceptance_policy_fingerprint": self.acceptance_policy_fingerprint,
            "status": self.status.value,
            "checks": [
                {"name": name, "passed": passed} for name, passed in self.checks
            ],
            "reasons": list(self.reasons),
        }

    def to_bytes(self) -> bytes:
        return _canonical_json(self.identity_payload()).encode("utf-8")


def evaluate_acceptance(
    plan: ExperimentPlan,
    evidence: ExperimentEvidence,
    policy: AcceptancePolicy,
) -> AcceptanceReport:
    """Apply a versioned policy without mutating experiment evidence."""

    if evidence.plan_fingerprint != plan.plan_fingerprint:
        raise ValueError("experiment evidence does not belong to plan.")
    checks: list[tuple[str, bool]] = []
    reasons: list[str] = []

    if policy.require_all_cells_evaluated:
        passed = all(
            resolution.status is CellResolutionStatus.EVALUATED
            for resolution in evidence.cell_resolutions
        )
        checks.append(("all_cells_evaluated", passed))
        if not passed:
            reasons.append("not all expected experiment cells are evaluated")

    if policy.require_required_metrics_computed:
        passed = True
        for resolution in evidence.cell_resolutions:
            if resolution.status is not CellResolutionStatus.EVALUATED:
                passed = False
                continue
            case = plan.experiment.benchmark.case_by_id(resolution.benchmark_case_id)
            for fingerprint in case.required_metric_spec_fingerprints:
                if resolution.metric_status(fingerprint) is not MetricStatus.COMPUTED:
                    passed = False
        checks.append(("required_metrics_computed", passed))
        if not passed:
            reasons.append("one or more required metric specs are not computed")

    verification_by_kind: dict[str, list[VerificationEvidenceRef]] = {}
    for item in evidence.verification_evidence:
        verification_by_kind.setdefault(item.evidence_kind, []).append(item)
    for kind in policy.required_verification_kinds:
        passed = any(
            item.status == "passed" for item in verification_by_kind.get(kind, [])
        )
        checks.append((f"verification:{kind}", passed))
        if not passed:
            reasons.append(f"required verification evidence {kind!r} has no passing fact")

    status = AcceptanceStatus.ACCEPTED if all(passed for _, passed in checks) else AcceptanceStatus.REJECTED
    return AcceptanceReport(
        experiment_evidence_id=evidence.evidence_id,
        acceptance_policy_fingerprint=policy.fingerprint(),
        status=status,
        checks=tuple(checks),
        reasons=tuple(reasons),
    )


@dataclass(frozen=True)
class ComparisonSet:
    """Identity-only comparison set over accepted, benchmark-compatible evidence."""

    benchmark_fingerprint: str
    experiment_evidence_ids: tuple[str, ...]
    comparison_id: str = field(init=False)

    def __post_init__(self) -> None:
        if len(self.experiment_evidence_ids) < 2:
            raise ValueError("comparison requires at least two accepted experiments.")
        if len(set(self.experiment_evidence_ids)) != len(self.experiment_evidence_ids):
            raise ValueError("comparison evidence ids must be unique.")
        object.__setattr__(
            self,
            "experiment_evidence_ids",
            tuple(sorted(self.experiment_evidence_ids)),
        )
        object.__setattr__(
            self,
            "comparison_id",
            _fingerprint(
                {
                    "benchmark_fingerprint": self.benchmark_fingerprint,
                    "experiment_evidence_ids": list(self.experiment_evidence_ids),
                }
            ),
        )


def build_comparison_set(
    accepted: tuple[tuple[ExperimentEvidence, AcceptanceReport], ...],
) -> ComparisonSet:
    if len(accepted) < 2:
        raise ValueError("comparison requires at least two evidence/report pairs.")
    benchmark_fingerprints: set[str] = set()
    evidence_ids: list[str] = []
    for evidence, report in accepted:
        if not isinstance(evidence, ExperimentEvidence):
            raise TypeError("comparison evidence must be ExperimentEvidence.")
        if not isinstance(report, AcceptanceReport):
            raise TypeError("comparison reports must be AcceptanceReport.")
        if report.experiment_evidence_id != evidence.evidence_id:
            raise ValueError("acceptance report does not belong to experiment evidence.")
        if report.status is not AcceptanceStatus.ACCEPTED:
            raise ValueError("comparison accepts only ACCEPTED experiment evidence.")
        benchmark_fingerprints.add(evidence.benchmark_fingerprint)
        evidence_ids.append(evidence.evidence_id)
    if len(benchmark_fingerprints) != 1:
        raise ValueError("comparison requires identical benchmark_fingerprint values.")
    return ComparisonSet(
        benchmark_fingerprint=next(iter(benchmark_fingerprints)),
        experiment_evidence_ids=tuple(evidence_ids),
    )


def comparison_metric_rows(
    comparison: ComparisonSet,
    experiment_evidence_by_id: dict[str, ExperimentEvidence],
    evaluation_evidence_by_id: dict[str, EvaluationEvidence],
) -> tuple[dict[str, Any], ...]:
    """Project deterministic metric rows without creating a new metric truth source."""

    rows: list[dict[str, Any]] = []
    for experiment_evidence_id in comparison.experiment_evidence_ids:
        experiment = experiment_evidence_by_id.get(experiment_evidence_id)
        if experiment is None:
            raise KeyError(experiment_evidence_id)
        if experiment.benchmark_fingerprint != comparison.benchmark_fingerprint:
            raise ValueError("comparison evidence benchmark identity drifted.")
        for resolution in experiment.cell_resolutions:
            if resolution.status is not CellResolutionStatus.EVALUATED:
                continue
            evidence_id = resolution.evaluation_evidence_id
            if evidence_id is None:
                raise ValueError("evaluated cell must reference evaluation evidence.")
            evaluation = evaluation_evidence_by_id.get(evidence_id)
            if evaluation is None:
                raise KeyError(evidence_id)
            for record in evaluation.metric_records:
                if record.job_id != resolution.expected_job_id:
                    continue
                rows.append(
                    {
                        "experiment_evidence_id": experiment.evidence_id,
                        "cell_id": resolution.cell_id,
                        "benchmark_case_id": resolution.benchmark_case_id,
                        "sut_id": resolution.sut_id,
                        "metric_spec_fingerprint": record.metric_spec_fingerprint,
                        "metric_name": record.metric_name,
                        "status": record.status.value,
                        "value": record.value,
                        "record_id": record.record_id,
                    }
                )
    return tuple(
        sorted(
            rows,
            key=lambda row: (
                row["benchmark_case_id"],
                row["sut_id"],
                row["cell_id"],
                row["metric_spec_fingerprint"],
                row["experiment_evidence_id"],
            ),
        )
    )
