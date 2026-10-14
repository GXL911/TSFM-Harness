import pandas as pd
import pytest

from tsfm_lab.benchmark import (
    AcceptancePolicy,
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ComparisonMember,
    ComparisonSet,
    ExperimentSpec,
    FileBenchmarkStore,
    SystemUnderTestSpec,
    evaluate_acceptance,
    materialize_experiment_plan,
    resolve_experiment_evidence,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.runtime.job import ModelRoute, RuntimePolicy
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _objects():
    dataset_spec = DatasetSpec(
        dataset_id="store-toy",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="rev-1",
    )
    task = ForecastTaskSpec(
        task_id="store-task",
        dataset=dataset_spec,
        horizon=1,
        context_length=2,
    )
    evaluation_plan = EvaluationPlan(
        metrics=(MetricSpec.from_dict("mae"),),
        plan_name="mae-only",
    )
    case = BenchmarkCaseSpec(
        case_id="store-case",
        task=task,
        protocol=RollingOriginProtocol.single_holdout(),
        evaluation_plan=evaluation_plan,
    )
    benchmark = BenchmarkSpec(
        benchmark_id="store-benchmark",
        benchmark_version="1",
        cases=(case,),
    )
    sut = SystemUnderTestSpec(
        sut_id="model-a",
        model_route=ModelRoute.from_dict("model-a", model_id="model-a/v1"),
        runtime_policy=RuntimePolicy.from_dict("local-default"),
    )
    experiment = ExperimentSpec(benchmark=benchmark, suts=(sut,))
    dataset = ForecastDataset(
        spec=dataset_spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=4, freq="h"),
                "y": [0.0, 1.0, 2.0, 3.0],
            }
        ),
    )
    plan = materialize_experiment_plan(experiment, {"store-case": dataset})
    evidence = resolve_experiment_evidence(plan, {})
    policy = AcceptancePolicy()
    report = evaluate_acceptance(plan, evidence, policy)
    comparison = ComparisonSet(
        benchmark_fingerprint=benchmark.fingerprint(),
        members=(
            ComparisonMember(
                experiment_evidence_id="a" * 64,
                acceptance_report_id="c" * 64,
            ),
            ComparisonMember(
                experiment_evidence_id="b" * 64,
                acceptance_report_id="d" * 64,
            ),
        ),
    )
    return benchmark, experiment, plan, evidence, policy, report, comparison


def test_file_benchmark_store_persists_control_plane_truth_idempotently(tmp_path):
    benchmark, experiment, plan, evidence, policy, report, comparison = _objects()
    store = FileBenchmarkStore(tmp_path / "benchmark-truth")

    benchmark_id = store.persist_benchmark(benchmark)
    experiment_id = store.persist_experiment(experiment)
    plan_id = store.persist_plan(plan)
    evidence_id = store.persist_evidence(evidence)
    policy_id = store.persist_acceptance_policy(policy)
    report_id = store.persist_acceptance(report)
    comparison_id = store.persist_comparison(comparison)

    assert benchmark_id == benchmark.fingerprint()
    assert experiment_id == experiment.fingerprint()
    assert plan_id == plan.plan_fingerprint
    assert evidence_id == evidence.evidence_id
    assert policy_id == policy.fingerprint()
    assert report_id == report.report_id
    assert comparison_id == comparison.comparison_id

    assert store.persist_plan(plan) == plan_id
    assert store.persist_acceptance_policy(policy) == policy_id
    assert store.read_bytes("plans", plan_id)
    assert store.read_bytes("evidence", evidence_id) == evidence.to_bytes()
    assert store.read_bytes("acceptance-policies", policy_id) == policy.to_bytes()
    assert store.read_bytes("comparisons", comparison_id) == comparison.to_bytes()


def test_file_benchmark_store_fails_closed_on_corruption(tmp_path):
    _, _, plan, _, _, _, _ = _objects()
    store = FileBenchmarkStore(tmp_path / "benchmark-truth")
    plan_id = store.persist_plan(plan)
    path = tmp_path / "benchmark-truth" / "plans" / f"{plan_id}.json"
    path.write_bytes(b"corrupted")

    with pytest.raises(RuntimeError, match="integrity verification failed"):
        store.read_bytes("plans", plan_id)

    with pytest.raises(RuntimeError, match="different or corrupted bytes"):
        store.persist_plan(plan)
