"""Executable architecture document for the canonical TSFM-Harness path.

If a maintainer understands this test, they should understand the core control
flow and the ownership boundaries between protocol, execution, evaluation, and
benchmark governance.
"""

from __future__ import annotations

import pandas as pd

from tsfm_lab.benchmark import (
    AcceptancePolicy,
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    evaluate_acceptance,
    execute_plan_cell,
    materialize_experiment_plan,
    resolve_experiment_evidence,
)
from tsfm_lab.benchmark.governance import AcceptanceStatus, CellObservation
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation import (
    EvaluationPlan,
    EvaluationTarget,
    MetricSpec,
    build_evaluation_evidence,
    build_evaluation_request,
    evaluate_request,
)
from tsfm_lab.execution import ExecutionCoordinator, InProcessProvider
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.protocol.runtime import iter_windows
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.spec import ForecastTaskSpec


def test_canonical_forecast_experiment_golden_path(tmp_path):
    # 1. Dataset + Task + Protocol define the forecasting problem before a model
    #    or execution provider is selected.
    dataset_spec = DatasetSpec(
        dataset_id="golden-path",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="rev-1",
    )
    dataset = ForecastDataset(
        spec=dataset_spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=4, freq="h"),
                "y": [1.0, 2.0, 3.0, 4.0],
            }
        ),
    )
    task = ForecastTaskSpec(
        task_id="golden-task",
        dataset=dataset_spec,
        horizon=1,
        context_length=3,
    )
    protocol = RollingOriginProtocol.single_holdout()
    evaluation_plan = EvaluationPlan(
        metrics=(MetricSpec.from_dict("mae"),),
        plan_name="mae-only",
    )

    # 2. Benchmark semantics are model-independent. The experiment adds the SUT,
    #    then materializes the complete expected matrix before execution.
    case = BenchmarkCaseSpec(
        case_id="golden-case",
        task=task,
        protocol=protocol,
        evaluation_plan=evaluation_plan,
    )
    benchmark = BenchmarkSpec(
        benchmark_id="golden-benchmark",
        benchmark_version="1",
        cases=(case,),
    )
    experiment = ExperimentSpec(
        benchmark=benchmark,
        suts=(
            SystemUnderTestSpec(
                sut_id="last-value",
                model_route=ModelRoute.from_dict("last_value"),
            ),
        ),
    )
    plan = materialize_experiment_plan(experiment, {case.case_id: dataset})
    assert len(plan.cells) == 1
    cell = plan.cells[0]

    # 3. Ground truth stays in ForecastWindow; the model-visible ForecastRequest
    #    embedded in the plan cell structurally cannot contain evaluation_target.
    window = tuple(iter_windows(dataset, task, protocol))[0]
    target = EvaluationTarget.from_window(window)
    assert cell.request.origin == window.origin
    assert not hasattr(cell.request, "evaluation_target")

    # 4. Benchmark dispatch reconstructs the exact planned semantic job. The
    #    provider performs the effect; the coordinator commits V0.10 truth.
    run_id = "golden-run"
    store = FileRunStore(tmp_path / "runs")
    store.start_run(run_id)
    coordinator = ExecutionCoordinator(store, InProcessProvider())
    execute_plan_cell(
        plan,
        cell.cell_id,
        run_id=run_id,
        coordinator=coordinator,
    )

    state = store.load_state(run_id)
    assert state.jobs[cell.expected_job_id].status is JobStatus.COMMITTED

    # 5. Evaluation consumes the committed forecast artifact plus evaluation-only
    #    truth; it does not score an ephemeral provider return value.
    evaluation_request = build_evaluation_request(
        store,
        run_id,
        cell.expected_job_id,
        target,
    )
    metric_records = evaluate_request(evaluation_request, plan=evaluation_plan)
    evaluation_evidence = build_evaluation_evidence(
        run_id,
        evaluation_plan,
        metric_records,
    )
    assert len(evaluation_evidence.metric_records) == 1
    assert evaluation_evidence.metric_records[0].value == 1.0

    # 6. Experiment evidence resolves the predeclared matrix. Acceptance is a
    #    separate policy decision over immutable evidence.
    experiment_evidence = resolve_experiment_evidence(
        plan,
        {
            cell.cell_id: CellObservation(
                run_id=run_id,
                job_id=cell.expected_job_id,
                job_status=JobStatus.COMMITTED,
                evaluation_evidence=evaluation_evidence,
            )
        },
    )
    report = evaluate_acceptance(
        plan,
        experiment_evidence,
        AcceptancePolicy(),
    )

    assert experiment_evidence.completeness_summary["evaluated"] == 1
    assert report.status is AcceptanceStatus.ACCEPTED
    assert report.experiment_evidence_id == experiment_evidence.evidence_id
