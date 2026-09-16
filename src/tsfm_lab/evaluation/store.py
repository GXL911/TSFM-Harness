from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path

from tsfm_lab.evaluation.contracts import EvaluationTarget
from tsfm_lab.evaluation.evidence import EvaluationEvidence

_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9._-]+$")


def _safe_component(value: str, *, label: str) -> str:
    if not isinstance(value, str) or not value or value in {".", ".."}:
        raise ValueError(f"{label} must be a non-empty safe path component.")
    if not _SAFE_COMPONENT.fullmatch(value):
        raise ValueError(
            f"{label} must be a safe path component containing only letters, "
            f"digits, '.', '_', and '-': {value!r}."
        )
    return value


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fsync_directory(path: Path) -> None:
    flags = getattr(os, "O_DIRECTORY", 0) | os.O_RDONLY
    try:
        fd = os.open(path, flags)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        _fsync_directory(path.parent)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def _persist_immutable(path: Path, data: bytes, *, expected_digest: str) -> None:
    actual_digest = _sha256(data)
    if actual_digest != expected_digest:
        raise RuntimeError(
            f"bytes digest {actual_digest} does not match expected identity {expected_digest}."
        )

    if path.exists():
        existing = path.read_bytes()
        existing_digest = _sha256(existing)
        if existing_digest != expected_digest:
            raise RuntimeError(
                f"immutable evaluation path {path} contains different or corrupted bytes."
            )
        if existing != data:
            raise RuntimeError(
                f"immutable evaluation path {path} has an identity collision."
            )
        return

    _atomic_write(path, data)


def _read_verified(path: Path, *, expected_digest: str) -> bytes:
    if not path.exists():
        raise FileNotFoundError(path)
    data = path.read_bytes()
    if _sha256(data) != expected_digest:
        raise RuntimeError(f"evaluation artifact integrity verification failed for {path}.")
    return data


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
        return self.root / _safe_component(run_id, label="run_id")

    def _target_path(
        self,
        run_id: str,
        job_id: str,
        target_fingerprint: str,
    ) -> Path:
        job_id = _safe_component(job_id, label="job_id")
        target_fingerprint = _safe_component(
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
        plan_fingerprint = _safe_component(
            plan_fingerprint,
            label="plan_fingerprint",
        )
        evidence_id = _safe_component(evidence_id, label="evidence_id")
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
        _persist_immutable(path, target.to_bytes(), expected_digest=fingerprint)
        return fingerprint

    def read_target_bytes(
        self,
        run_id: str,
        job_id: str,
        target_fingerprint: str,
    ) -> bytes:
        path = self._target_path(run_id, job_id, target_fingerprint)
        return _read_verified(path, expected_digest=target_fingerprint)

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
        _persist_immutable(path, data, expected_digest=evidence_id)
        return evidence_id

    def read_evidence_bytes(
        self,
        run_id: str,
        plan_fingerprint: str,
        evidence_id: str,
    ) -> bytes:
        path = self._evidence_path(run_id, plan_fingerprint, evidence_id)
        return _read_verified(path, expected_digest=evidence_id)
