from pathlib import Path

import numpy as np
import pytest

from tsfm_lab.evaluation.contracts import EvaluationTarget
from tsfm_lab.evaluation.evidence import EvaluationEvidence
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.evaluation.records import (
    MetricFamily,
    MetricRecord,
    ReductionKind,
)
from tsfm_lab.evaluation.store import FileEvaluationStore
from tsfm_lab.tasks.origin import ForecastOrigin


def _target() -> EvaluationTarget:
    return EvaluationTarget(
        task_fingerprint="task-001",
        origin=ForecastOrigin(
            target_start_index=10,
            timestamp="2026-01-01T10:00:00",
            origin_id="origin-10",
        ),
        series_key=("DE",),
        feature_names=("y",),
        values=np.array([[1.0], [2.0]], dtype=np.float32),
    )


def _plan() -> EvaluationPlan:
    return EvaluationPlan(
        plan_name="store-test",
        metrics=(MetricSpec.from_dict("rmse"),),
    )


def _metric_record(plan: EvaluationPlan) -> MetricRecord:
    spec = plan.metrics[0]
    return MetricRecord(
        run_id="run-eval-store",
        job_id="job-001",
        task_fingerprint="task-001",
        request_fingerprint="request-001",
        model_route_fingerprint="model-route-001",
        runtime_policy_fingerprint="runtime-policy-001",
        target_fingerprint="c" * 64,
        forecast_artifact_sha256="a" * 64,
        series_key=("DE",),
        origin=ForecastOrigin(
            target_start_index=10,
            timestamp="2026-01-01T10:00:00",
            origin_id="origin-10",
        ),
        metric_name="rmse",
        metric_spec_fingerprint=spec.fingerprint(),
        metric_version=spec.version,
        family=MetricFamily.POINT_ACCURACY,
        value=1.0,
        numerator=2.0,
        normalizer=2.0,
        sample_count=2,
        reduction=ReductionKind.ROOT_MEAN,
        dimensions={"feature_names": ["y"]},
    )


def _evidence() -> EvaluationEvidence:
    plan = _plan()
    return EvaluationEvidence(
        run_id="run-eval-store",
        plan=plan,
        metric_records=(_metric_record(plan),),
    )


def test_evaluation_target_bytes_are_deterministic_and_round_trippable():
    target = _target()
    data = target.to_bytes()

    restored = EvaluationTarget.from_bytes(data)

    assert restored.to_bytes() == data
    assert restored.fingerprint() == target.fingerprint()
    assert restored.values.dtype == np.float64
    assert not restored.values.flags.writeable


def test_file_evaluation_store_persists_target_idempotently(tmp_path: Path):
    store = FileEvaluationStore(tmp_path / "evaluations")
    target = _target()

    first = store.persist_target("run-001", "job-001", target)
    second = store.persist_target("run-001", "job-001", target)

    assert first == target.fingerprint()
    assert second == first
    restored = store.load_target("run-001", "job-001", first)
    assert restored.to_bytes() == target.to_bytes()


def test_file_evaluation_store_detects_target_corruption(tmp_path: Path):
    root = tmp_path / "evaluations"
    store = FileEvaluationStore(root)
    target = _target()
    fingerprint = store.persist_target("run-001", "job-001", target)

    path = root / "run-001" / "targets" / "job-001" / f"{fingerprint}.json"
    path.write_bytes(b"corrupted")

    with pytest.raises(RuntimeError, match="integrity"):
        store.read_target_bytes("run-001", "job-001", fingerprint)

    with pytest.raises(RuntimeError, match="different or corrupted"):
        store.persist_target("run-001", "job-001", target)


def test_file_evaluation_store_persists_evidence_idempotently(tmp_path: Path):
    root = tmp_path / "evaluations"
    store = FileEvaluationStore(root)
    evidence = _evidence()

    first = store.persist_evidence(evidence)
    second = store.persist_evidence(evidence)

    assert first == evidence.evidence_id
    assert second == first
    stored = store.read_evidence_bytes(
        evidence.run_id,
        evidence.plan_fingerprint,
        evidence.evidence_id,
    )
    assert stored == evidence.to_bytes()


def test_file_evaluation_store_detects_evidence_corruption(tmp_path: Path):
    root = tmp_path / "evaluations"
    store = FileEvaluationStore(root)
    evidence = _evidence()
    store.persist_evidence(evidence)

    path = (
        root
        / evidence.run_id
        / "plans"
        / evidence.plan_fingerprint
        / "evidence"
        / f"{evidence.evidence_id}.json"
    )
    path.write_bytes(b"corrupted")

    with pytest.raises(RuntimeError, match="integrity"):
        store.read_evidence_bytes(
            evidence.run_id,
            evidence.plan_fingerprint,
            evidence.evidence_id,
        )


def test_file_evaluation_store_rejects_unsafe_path_components(tmp_path: Path):
    store = FileEvaluationStore(tmp_path / "evaluations")

    with pytest.raises(ValueError, match="safe path component"):
        store.persist_target("../escape", "job-001", _target())
