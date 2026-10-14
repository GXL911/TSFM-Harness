import pandas as pd
import pytest

from tsfm_lab.benchmark.control import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
)
from tsfm_lab.benchmark.governance import (
    AcceptancePolicy,
    AcceptanceStatus,
    CellObservation,
    CellResolutionStatus,
    build_comparison_set,
    comparison_metric_rows,
    evaluate_acceptance,
    resolve_experiment_evidence,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.evidence import EvaluationEvidence
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.evaluation.records import (
    MetricFamily,
    MetricRecord,
    MetricStatus,
    ReductionKind,
)
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.runtime.job import ModelRoute, RuntimePolicy
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _dataset_spec(*, revision: str = "rev-1") -> DatasetSpec:
    return DatasetSpec(
        dataset_id="toy",
        target_columns=("y",),
        frequency="1h",
        time_column="timestamp",
        data_revision=revision,
    )


def _task(*, revision: str = "rev-1", horizon: int = 2) -> ForecastTaskSpec:
    return ForecastTaskSpec(
        task_id="toy-task",
        dataset=_dataset_spec(revision=revision),
        horizon=horizon,
        context_length=3,
        quantiles=(0.1, 0.5, 0.9),
    )


def _dataset(spec: DatasetSpec | None = None) -> ForecastDataset:
    return ForecastDataset(
        spec=spec or _dataset_spec(),
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=6, freq="h"),
                "y": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
            }
        ),
    )


def _evaluation_plan() -> EvaluationPlan:
    return EvaluationPlan(metrics=(MetricSpec.from_dict("mae"),), plan_name="mae-only")


def _case(
    *,
    revision: str = "rev-1",
    horizon: int = 2,
    stride: int = 1,
) -> BenchmarkCaseSpec:
    return BenchmarkCaseSpec(
        case_id="toy-case",
        task=_task(revision=revision, horizon=horizon),
        protocol=RollingOriginProtocol(stride=stride, num_origins=2),
        evaluation_plan=_evaluation_plan(),
    )


def _benchmark(case: BenchmarkCaseSpec | None = None) -> BenchmarkSpec:
    return BenchmarkSpec(
        benchmark_id="toy-benchmark",
        benchmark_version="1",
        cases=(case or _case(),),
    )


def _sut(name: str) -> SystemUnderTestSpec:
    return SystemUnderTestSpec(
        sut_id=name,
        display_name=name.upper(),
        model_route=ModelRoute.from_dict(name, model_id=f"{name}/v1"),
        runtime_policy=RuntimePolicy.from_dict("local-default"),
    )


def _experiment(
    *,
    benchmark: BenchmarkSpec | None = None,
    suts: tuple[SystemUnderTestSpec, ...] | None = None,
) -> ExperimentSpec:
    return ExperimentSpec(
        benchmark=benchmark or _benchmark(),
        suts=suts or (_sut("model-a"), _sut("model-b")),
    )


def _metric_record(cell, case: BenchmarkCaseSpec, *, status=MetricStatus.COMPUTED):
    spec = case.evaluation_plan.metrics[0]
    origin = ForecastOrigin(
        target_start_index=cell.origin_target_start_index,
        timestamp=cell.origin_timestamp,
        origin_id=f"origin-{cell.origin_target_start_index}",
    )
    if status is MetricStatus.COMPUTED:
        value = 1.0
        numerator = 1.0
        normalizer = 1.0
        sample_count = 1
        reduction = ReductionKind.MEAN
        reason = None
    else:
        value = None
        numerator = None
        normalizer = None
        sample_count = 0
        reduction = ReductionKind.NONE
        reason = "synthetic inapplicability"
    return MetricRecord(
        run_id=f"run-{cell.cell_id[:8]}",
        job_id=cell.expected_job_id,
        task_fingerprint=cell.task_fingerprint,
        request_fingerprint=cell.request_fingerprint,
        model_route_fingerprint=cell.model_route_fingerprint,
        runtime_policy_fingerprint=cell.runtime_policy_fingerprint,
        target_fingerprint=f"target-{cell.cell_id}",
        forecast_artifact_sha256="a" * 64,
        series_key=cell.series_key,
        origin=origin,
        metric_name=spec.name,
        metric_version=spec.version,
        metric_spec_fingerprint=spec.fingerprint(),
        family=MetricFamily.POINT_ACCURACY,
        value=value,
        numerator=numerator,
        normalizer=normalizer,
        sample_count=sample_count,
        reduction=reduction,
        status=status,
        reason=reason,
    )


def _observation(cell, case, *, status=MetricStatus.COMPUTED) -> CellObservation:
    record = _metric_record(cell, case, status=status)
    evidence = EvaluationEvidence(
        run_id=record.run_id,
        plan=case.evaluation_plan,
        metric_records=(record,),
    )
    return CellObservation(
        run_id=record.run_id,
        job_id=cell.expected_job_id,
        job_status=JobStatus.COMMITTED,
        evaluation_evidence=evidence,
    )


def _fully_evaluated(plan, *, first_metric_status=MetricStatus.COMPUTED):
    observations = {}
    evaluations = {}
    for index, cell in enumerate(plan.cells):
        case = plan.experiment.benchmark.case_by_id(cell.benchmark_case_id)
        status = first_metric_status if index == 0 else MetricStatus.COMPUTED
        observation = _observation(cell, case, status=status)
        observations[cell.cell_id] = observation
        evidence = observation.evaluation_evidence
        assert evidence is not None
        evaluations[evidence.evidence_id] = evidence
    return observations, evaluations


def test_benchmark_identity_tracks_task_data_protocol_and_evaluation_semantics():
    base = _benchmark()
    assert base.fingerprint() != _benchmark(_case(revision="rev-2")).fingerprint()
    assert base.fingerprint() != _benchmark(_case(horizon=1)).fingerprint()
    assert base.fingerprint() != _benchmark(_case(stride=2)).fingerprint()

    alternate_plan = EvaluationPlan(
        metrics=(MetricSpec.from_dict("rmse"),),
        plan_name="rmse-only",
    )
    alternate_case = BenchmarkCaseSpec(
        case_id="toy-case",
        task=_task(),
        protocol=RollingOriginProtocol(num_origins=2),
        evaluation_plan=alternate_plan,
    )
    assert base.fingerprint() != _benchmark(alternate_case).fingerprint()


def test_benchmark_identity_is_model_independent():
    benchmark = _benchmark()
    experiment_a = _experiment(benchmark=benchmark, suts=(_sut("model-a"),))
    experiment_b = _experiment(benchmark=benchmark, suts=(_sut("model-z"),))

    assert experiment_a.benchmark.fingerprint() == experiment_b.benchmark.fingerprint()
    assert experiment_a.fingerprint() != experiment_b.fingerprint()


def test_materialized_plan_is_complete_deterministic_and_job_exact():
    experiment = _experiment()
    dataset = _dataset(experiment.benchmark.cases[0].task.dataset)
    first = materialize_experiment_plan(experiment, {"toy-case": dataset})
    second = materialize_experiment_plan(experiment, {"toy-case": dataset})

    assert len(first.cells) == 4  # 2 origins x 2 SUTs
    assert first.plan_fingerprint == second.plan_fingerprint
    assert [cell.cell_id for cell in first.cells] == [cell.cell_id for cell in second.cells]
    assert len({cell.expected_job_id for cell in first.cells}) == 4
    assert all(cell.request.task_fingerprint == cell.task_fingerprint for cell in first.cells)


def test_missing_observation_remains_explicit_in_experiment_evidence():
    experiment = _experiment(suts=(_sut("model-a"),))
    plan = materialize_experiment_plan(
        experiment,
        {"toy-case": _dataset(experiment.benchmark.cases[0].task.dataset)},
    )
    case = experiment.benchmark.cases[0]
    observation = _observation(plan.cells[0], case)
    evidence = resolve_experiment_evidence(
        plan,
        {plan.cells[0].cell_id: observation},
    )

    assert evidence.completeness_summary[CellResolutionStatus.EVALUATED.value] == 1
    assert evidence.completeness_summary[CellResolutionStatus.MISSING.value] == 1


def test_strict_acceptance_rejects_required_metric_not_applicable():
    experiment = _experiment(suts=(_sut("model-a"),))
    plan = materialize_experiment_plan(
        experiment,
        {"toy-case": _dataset(experiment.benchmark.cases[0].task.dataset)},
    )
    observations, _ = _fully_evaluated(
        plan,
        first_metric_status=MetricStatus.NOT_APPLICABLE,
    )
    evidence = resolve_experiment_evidence(plan, observations)
    report = evaluate_acceptance(plan, evidence, AcceptancePolicy())

    assert report.status is AcceptanceStatus.REJECTED
    assert any("required metric" in reason for reason in report.reasons)


def test_strict_acceptance_accepts_complete_computed_experiment():
    experiment = _experiment(suts=(_sut("model-a"),))
    plan = materialize_experiment_plan(
        experiment,
        {"toy-case": _dataset(experiment.benchmark.cases[0].task.dataset)},
    )
    observations, _ = _fully_evaluated(plan)
    evidence = resolve_experiment_evidence(plan, observations)
    report = evaluate_acceptance(plan, evidence, AcceptancePolicy())

    assert report.status is AcceptanceStatus.ACCEPTED


def _accepted_single_model_experiment(model_name: str, benchmark=None):
    experiment = _experiment(
        benchmark=benchmark or _benchmark(),
        suts=(_sut(model_name),),
    )
    plan = materialize_experiment_plan(
        experiment,
        {"toy-case": _dataset(experiment.benchmark.cases[0].task.dataset)},
    )
    observations, evaluations = _fully_evaluated(plan)
    evidence = resolve_experiment_evidence(plan, observations)
    report = evaluate_acceptance(plan, evidence, AcceptancePolicy())
    assert report.status is AcceptanceStatus.ACCEPTED
    return plan, evidence, report, evaluations


def test_comparison_requires_accepted_identical_benchmark_identity():
    _, evidence_a, report_a, _ = _accepted_single_model_experiment("model-a")
    _, evidence_b, report_b, _ = _accepted_single_model_experiment("model-b")
    comparison = build_comparison_set(
        ((evidence_a, report_a), (evidence_b, report_b))
    )
    assert comparison.benchmark_fingerprint == evidence_a.benchmark_fingerprint

    incompatible = _benchmark(_case(revision="rev-2"))
    _, evidence_c, report_c, _ = _accepted_single_model_experiment(
        "model-c",
        benchmark=incompatible,
    )
    with pytest.raises(ValueError, match="identical benchmark_fingerprint"):
        build_comparison_set(((evidence_a, report_a), (evidence_c, report_c)))


def test_comparison_rows_remain_projections_of_metric_record_truth():
    _, evidence_a, report_a, evaluations_a = _accepted_single_model_experiment("model-a")
    _, evidence_b, report_b, evaluations_b = _accepted_single_model_experiment("model-b")
    comparison = build_comparison_set(
        ((evidence_a, report_a), (evidence_b, report_b))
    )
    experiments = {
        evidence_a.evidence_id: evidence_a,
        evidence_b.evidence_id: evidence_b,
    }
    evaluations = {**evaluations_a, **evaluations_b}
    rows = comparison_metric_rows(comparison, experiments, evaluations)

    source_record_ids = {
        record.record_id
        for evidence in evaluations.values()
        for record in evidence.metric_records
    }
    assert len(rows) == 4
    assert {row["record_id"] for row in rows} == source_record_ids
