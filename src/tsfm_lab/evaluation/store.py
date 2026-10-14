from __future__ import annotations

from pathlib import Path

from tsfm_lab._internal.durable_io import (
    persist_immutable,
    read_verified,
    safe_component,
)
from tsfm_lab.evaluation.contracts import EvaluationTarget
from tsfm_lab.evaluation.evidence import EvaluationEvidence


class FileEvaluationStore:
    """Single-writer store for immutable evaluation-only truth and evidence.

    This store is deliberately separate from V0.10 ``FileRunStore``. Run events
    remain canonical execution truth. Evaluation targets and evidence are
    deterministic downstream artifacts that can be independently replayed and
    integrity-checked without redefining job execution state.
    """

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def _run_dir(self, run_id: str) -> Path:
        return self.root / safe_component(run_id, label="run_id")

    def _target_path(
        self,
        run_id: str,
        job_id: str,
        target_fingerprint: str,
    ) -> Path:
        job_id = safe_component(job_id, label="job_id")
        target_fingerprint = safe_component(
            target_fingerprint,
            label="target_fingerprint",
        )
        return (
            self._run_dir(run_id)
            / "targets"
            / job_id
            / f"{target_fingerprint}.json"
        )

    def _evidence_path(
        self,
        run_id: str,
        plan_fingerprint: str,
        evidence_id: str,
    ) -> Path:
        plan_fingerprint = safe_component(
            plan_fingerprint,
            label="plan_fingerprint",
        )
        evidence_id = safe_component(evidence_id, label="evidence_id")
        return (
            self._run_dir(run_id)
            / "plans"
            / plan_fingerprint
            / "evidence"
            / f"{evidence_id}.json"
        )

    def persist_target(
        self,
        run_id: str,
        job_id: str,
        target: EvaluationTarget,
    ) -> str:
        """Persist one canonical evaluation target idempotently and immutably."""

        if not isinstance(target, EvaluationTarget):
            raise TypeError("target must be an EvaluationTarget.")
        fingerprint = target.fingerprint()
        path = self._target_path(run_id, job_id, fingerprint)
        persist_immutable(
            path,
            target.to_bytes(),
            expected_digest=fingerprint,
            kind="evaluation",
        )
        return fingerprint

    def read_target_bytes(
        self,
        run_id: str,
        job_id: str,
        target_fingerprint: str,
    ) -> bytes:
        path = self._target_path(run_id, job_id, target_fingerprint)
        return read_verified(
            path,
            expected_digest=target_fingerprint,
            kind="evaluation",
        )

    def load_target(
        self,
        run_id: str,
        job_id: str,
        target_fingerprint: str,
    ) -> EvaluationTarget:
        data = self.read_target_bytes(run_id, job_id, target_fingerprint)
        target = EvaluationTarget.from_bytes(data)
        if target.fingerprint() != target_fingerprint:
            raise RuntimeError("decoded evaluation target identity does not match path.")
        return target

    def persist_evidence(self, evidence: EvaluationEvidence) -> str:
        """Persist deterministic evaluation evidence idempotently and immutably."""

        if not isinstance(evidence, EvaluationEvidence):
            raise TypeError("evidence must be an EvaluationEvidence.")
        data = evidence.to_bytes()
        evidence_id = evidence.evidence_id
        path = self._evidence_path(
            evidence.run_id,
            evidence.plan_fingerprint,
            evidence_id,
        )
        persist_immutable(
            path,
            data,
            expected_digest=evidence_id,
            kind="evaluation",
        )
        return evidence_id

    def read_evidence_bytes(
        self,
        run_id: str,
        plan_fingerprint: str,
        evidence_id: str,
    ) -> bytes:
        path = self._evidence_path(run_id, plan_fingerprint, evidence_id)
        return read_verified(
            path,
            expected_digest=evidence_id,
            kind="evaluation",
        )
