import pandas as pd
import pytest

from tsfm_lab.benchmark import (
    AcceptancePolicy,
    AcceptanceStatus,
    BenchmarkCaseSpec,
    BenchmarkSpec,
    CellObservation,
    CellResolution,
    CellResolutionStatus,
    ExperimentEvidence,
    ExperimentSpec,
    SystemUnderTestSpec,
    build_comparison_set,
    evaluate_acceptance,
    materialize_experiment_plan,
    resolve_experiment_evidence,
)
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.runtime.job import ModelRoute, RuntimePolicy
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _dataset_spec() -> DatasetSpec:
    return DatasetSpec(
        dataset_id="semantics-toy",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="rev-1",
    )


def _task() -> ForecastTaskSpec:
    return ForecastTaskSpec(
        task_id="semantics-task",
        dataset=_dataset_spec(),
        horizon=1,
        context_length=2,
    )


def _dataset() -> ForecastDataset:
    spec = _dataset_spec()
    return ForecastDataset(
        spec=spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=4, freq="h"),
                "y": [0.0, 1.0, 2.0, 3.0],
            }
        ),
    )


def _plan_two_metrics() -> EvaluationPlan:
    return EvaluationPlan(
        metrics=(MetricSpec.from_dict("mae"), MetricSpec.from_dict("rmse")),
        plan_name="mae-rmse",
    )


def _case(*, evaluation_plan: EvaluationPlan | None = None, **kwargs) -> BenchmarkCaseSpec:
    return BenchmarkCaseSpec(
        case_id="semantics-case",
        task=_task(),
        protocol=RollingOriginProtocol.single_holdout(),
        evaluation_plan=evaluation_plan
        or EvaluationPlan(
            metrics=(MetricSpec.from_dict("mae"),),
            plan_name="mae-only",
        ),
        **kwargs,
    )


def _benchmark(case: BenchmarkCaseSpec | None = None) -> BenchmarkSpec:
    return BenchmarkSpec(
        benchmark_id="semantics-benchmark",
        benchmark_version="1",
        cases=(case or _case(),),
    )


def _sut(name: str) -> SystemUnderTestSpec:
    return SystemUnderTestSpec(
        sut_id=name,
        model_route=ModelRoute.from_dict(name, model_id=f"{name}/v1"),
        runtime_policy=RuntimePolicy.from_dict("local-default"),
    )


def _materialize(experiment: ExperimentSpec):
    return materialize_experiment_plan(
        experiment,
        {"semantics-case": _dataset()},
    )


def test_metric_specs_must_be_classified_exactly_once():
    plan = _plan_two_metrics()
    mae, rmse = (metric.fingerprint() for metric in plan.metrics)

    case = _case(
        evaluation_plan=plan,
        optional_metric_spec_fingerprints=(rmse,),
    )
    assert case.required_metric_spec_fingerprints == (mae,)
    assert case.optional_metric_spec_fingerprints == (rmse,)

    all_optional = _case(
        evaluation_plan=plan,
        required_metric_spec_fingerprints=(),
        optional_metric_spec_fingerprints=(mae, rmse),
    )
    assert all_optional.required_metric_spec_fingerprints == ()

    with pytest.raises(ValueError, match="classified exactly once"):
        _case(
            evaluation_plan=plan,
            required_metric_spec_fingerprints=(mae,),
            optional_metric_spec_fingerprints=(),
        )


def test_experiment_identity_is_independent_of_sut_input_order():
    benchmark = _benchmark()
    first = ExperimentSpec(
        benchmark=benchmark,
        suts=(_sut("model-b"), _sut("model-a")),
    )
    second = ExperimentSpec(
        benchmark=benchmark,
        suts=(_sut("model-a"), _sut("model-b")),
    )

    assert first.fingerprint() == second.fingerprint()
    assert tuple(sut.sut_id for sut in first.suts) == ("model-a", "model-b")


def test_repetitions_create_distinct_cells_but_require_distinct_execution_instances():
    experiment = ExperimentSpec(
        benchmark=_benchmark(),
        suts=(_sut("model-a"),),
        repetitions=2,
    )
    plan = _materialize(experiment)

    assert len(plan.cells) == 2
    assert {cell.repetition_id for cell in plan.cells} == {1, 2}
    assert len({cell.cell_id for cell in plan.cells}) == 2
    assert len({cell.expected_job_id for cell in plan.cells}) == 1

    shared = CellObservation(
        run_id="run-shared",
        job_id=plan.cells[0].expected_job_id,
        job_status=JobStatus.COMMITTED,
    )
    with pytest.raises(
        ValueError,
        match="one execution instance cannot resolve multiple experiment cells",
    ):
        resolve_experiment_evidence(
            plan,
            {plan.cells[0].cell_id: shared, plan.cells[1].cell_id: shared},
        )

    distinct = {
        cell.cell_id: CellObservation(
            run_id=f"run-repetition-{cell.repetition_id}",
            job_id=cell.expected_job_id,
            job_status=JobStatus.COMMITTED,
        )
        for cell in plan.cells
    }
    evidence = resolve_experiment_evidence(plan, distinct)
    assert evidence.completeness_summary[
        CellResolutionStatus.COMMITTED_UNEVALUATED.value
    ] == 2


def test_acceptance_rejects_handcrafted_evidence_that_omits_expected_cells():
    experiment = ExperimentSpec(
        benchmark=_benchmark(),
        suts=(_sut("model-a"),),
        repetitions=2,
    )
    plan = _materialize(experiment)
    cell = plan.cells[0]
    forged = ExperimentEvidence(
        benchmark_fingerprint=plan.benchmark_fingerprint,
        experiment_fingerprint=plan.experiment_fingerprint,
        plan_fingerprint=plan.plan_fingerprint,
        cell_resolutions=(
            CellResolution(
                cell_id=cell.cell_id,
                benchmark_case_id=cell.benchmark_case_id,
                sut_id=cell.sut_id,
                expected_job_id=cell.expected_job_id,
                status=CellResolutionStatus.MISSING,
            ),
        ),
    )

    with pytest.raises(
        ValueError,
        match="must resolve exactly the expected experiment cells",
    ):
        evaluate_acceptance(plan, forged, AcceptancePolicy())


def test_comparison_members_retain_acceptance_report_provenance():
    benchmark = _benchmark()
    pairs = []
    for model_name in ("model-a", "model-b"):
        experiment = ExperimentSpec(
            benchmark=benchmark,
            suts=(_sut(model_name),),
        )
        plan = _materialize(experiment)
        observations = {
            cell.cell_id: CellObservation(
                run_id=f"run-{model_name}",
                job_id=cell.expected_job_id,
                job_status=JobStatus.COMMITTED,
            )
            for cell in plan.cells
        }
        evidence = resolve_experiment_evidence(plan, observations)
        policy = AcceptancePolicy(
            require_all_cells_evaluated=False,
            require_required_metrics_computed=False,
        )
        report = evaluate_acceptance(plan, evidence, policy)
        assert report.status is AcceptanceStatus.ACCEPTED
        pairs.append((evidence, report))

    comparison = build_comparison_set(tuple(pairs))
    assert {
        member.experiment_evidence_id for member in comparison.members
    } == {evidence.evidence_id for evidence, _ in pairs}
    assert {
        member.acceptance_report_id for member in comparison.members
    } == {report.report_id for _, report in pairs}
