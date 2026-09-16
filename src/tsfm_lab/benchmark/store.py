from __future__ import annotations

from pathlib import Path
from typing import Any

from tsfm_lab._internal.canonical import canonical_json, validate_sha256_hex
from tsfm_lab._internal.durable_io import persist_immutable, read_verified
from tsfm_lab.benchmark.control import BenchmarkSpec, ExperimentPlan, ExperimentSpec
from tsfm_lab.benchmark.governance import (
    AcceptancePolicy,
    AcceptanceReport,
    ComparisonSet,
    ExperimentEvidence,
)


def _canonical_bytes(raw: dict[str, Any]) -> bytes:
    return canonical_json(raw).encode("utf-8")


def _validate_digest(value: str) -> str:
    validate_sha256_hex(value, label="content identity")
    return value


class FileBenchmarkStore:
    """Single-writer immutable store for V0.12 control-plane identity/evidence.

    The store never copies V0.10 forecast artifacts or V0.11 metric truth. It
    persists only benchmark/experiment/plan identity and experiment-level
    evidence/acceptance/comparison projections.
    """

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def _path(self, kind: str, identity: str) -> Path:
        return self.root / kind / f"{_validate_digest(identity)}.json"

    def persist_benchmark(self, benchmark: BenchmarkSpec) -> str:
        if not isinstance(benchmark, BenchmarkSpec):
            raise TypeError("benchmark must be a BenchmarkSpec.")
        identity = benchmark.fingerprint()
        data = _canonical_bytes(benchmark.identity_payload())
        return persist_immutable(
            self._path("benchmarks", identity),
            data,
            expected_digest=identity,
            kind="benchmark",
        )

    def persist_experiment(self, experiment: ExperimentSpec) -> str:
        if not isinstance(experiment, ExperimentSpec):
            raise TypeError("experiment must be an ExperimentSpec.")
        identity = experiment.fingerprint()
        data = _canonical_bytes(experiment.identity_payload())
        return persist_immutable(
            self._path("experiments", identity),
            data,
            expected_digest=identity,
            kind="benchmark",
        )

    def persist_plan(self, plan: ExperimentPlan) -> str:
        if not isinstance(plan, ExperimentPlan):
            raise TypeError("plan must be an ExperimentPlan.")
        identity = plan.plan_fingerprint
        data = _canonical_bytes(plan.identity_payload())
        return persist_immutable(
            self._path("plans", identity),
            data,
            expected_digest=identity,
            kind="benchmark",
        )

    def persist_evidence(self, evidence: ExperimentEvidence) -> str:
        if not isinstance(evidence, ExperimentEvidence):
            raise TypeError("evidence must be ExperimentEvidence.")
        return persist_immutable(
            self._path("evidence", evidence.evidence_id),
            evidence.to_bytes(),
            expected_digest=evidence.evidence_id,
            kind="benchmark",
        )

    def persist_acceptance_policy(self, policy: AcceptancePolicy) -> str:
        if not isinstance(policy, AcceptancePolicy):
            raise TypeError("policy must be an AcceptancePolicy.")
        identity = policy.fingerprint()
        return persist_immutable(
            self._path("acceptance-policies", identity),
            policy.to_bytes(),
            expected_digest=identity,
            kind="benchmark",
        )

    def persist_acceptance(self, report: AcceptanceReport) -> str:
        if not isinstance(report, AcceptanceReport):
            raise TypeError("report must be an AcceptanceReport.")
        return persist_immutable(
            self._path("acceptance", report.report_id),
            report.to_bytes(),
            expected_digest=report.report_id,
            kind="benchmark",
        )

    def persist_comparison(self, comparison: ComparisonSet) -> str:
        if not isinstance(comparison, ComparisonSet):
            raise TypeError("comparison must be a ComparisonSet.")
        return persist_immutable(
            self._path("comparisons", comparison.comparison_id),
            comparison.to_bytes(),
            expected_digest=comparison.comparison_id,
            kind="benchmark",
        )

    def read_bytes(self, kind: str, identity: str) -> bytes:
        if kind not in {
            "benchmarks",
            "experiments",
            "plans",
            "evidence",
            "acceptance-policies",
            "acceptance",
            "comparisons",
        }:
            raise ValueError("unknown benchmark artifact kind.")
        return read_verified(
            self._path(kind, identity),
            expected_digest=identity,
            kind="benchmark",
        )
