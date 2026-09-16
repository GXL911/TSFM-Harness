from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from tsfm_lab.benchmark.control import BenchmarkSpec, ExperimentPlan, ExperimentSpec
from tsfm_lab.benchmark.governance import (
    AcceptancePolicy,
    AcceptanceReport,
    ComparisonSet,
    ExperimentEvidence,
)


def _canonical_bytes(raw: dict[str, Any]) -> bytes:
    return json.dumps(
        raw,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _validate_digest(value: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError("content identity must be a 64-character SHA-256 digest.")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError("content identity must be hexadecimal.") from exc
    return value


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


def _persist_immutable(path: Path, data: bytes, identity: str) -> str:
    _validate_digest(identity)
    if _sha256(data) != identity:
        raise RuntimeError("canonical bytes do not match declared content identity.")
    if path.exists():
        current = path.read_bytes()
        if _sha256(current) != identity or current != data:
            raise RuntimeError(
                f"immutable benchmark path {path} contains different or corrupted bytes."
            )
        return identity
    _atomic_write(path, data)
    return identity


def _read_verified(path: Path, identity: str) -> bytes:
    _validate_digest(identity)
    if not path.exists():
        raise FileNotFoundError(path)
    data = path.read_bytes()
    if _sha256(data) != identity:
        raise RuntimeError(f"benchmark artifact integrity verification failed for {path}.")
    return data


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
        return _persist_immutable(self._path("benchmarks", identity), data, identity)

    def persist_experiment(self, experiment: ExperimentSpec) -> str:
        if not isinstance(experiment, ExperimentSpec):
            raise TypeError("experiment must be an ExperimentSpec.")
        identity = experiment.fingerprint()
        data = _canonical_bytes(experiment.identity_payload())
        return _persist_immutable(self._path("experiments", identity), data, identity)

    def persist_plan(self, plan: ExperimentPlan) -> str:
        if not isinstance(plan, ExperimentPlan):
            raise TypeError("plan must be an ExperimentPlan.")
        identity = plan.plan_fingerprint
        data = _canonical_bytes(plan.identity_payload())
        return _persist_immutable(self._path("plans", identity), data, identity)

    def persist_evidence(self, evidence: ExperimentEvidence) -> str:
        if not isinstance(evidence, ExperimentEvidence):
            raise TypeError("evidence must be ExperimentEvidence.")
        return _persist_immutable(
            self._path("evidence", evidence.evidence_id),
            evidence.to_bytes(),
            evidence.evidence_id,
        )

    def persist_acceptance_policy(self, policy: AcceptancePolicy) -> str:
        if not isinstance(policy, AcceptancePolicy):
            raise TypeError("policy must be an AcceptancePolicy.")
        identity = policy.fingerprint()
        return _persist_immutable(
            self._path("acceptance-policies", identity),
            policy.to_bytes(),
            identity,
        )

    def persist_acceptance(self, report: AcceptanceReport) -> str:
        if not isinstance(report, AcceptanceReport):
            raise TypeError("report must be an AcceptanceReport.")
        return _persist_immutable(
            self._path("acceptance", report.report_id),
            report.to_bytes(),
            report.report_id,
        )

    def persist_comparison(self, comparison: ComparisonSet) -> str:
        if not isinstance(comparison, ComparisonSet):
            raise TypeError("comparison must be a ComparisonSet.")
        return _persist_immutable(
            self._path("comparisons", comparison.comparison_id),
            comparison.to_bytes(),
            comparison.comparison_id,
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
        return _read_verified(self._path(kind, identity), identity)
