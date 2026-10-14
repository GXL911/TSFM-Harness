from __future__ import annotations

import json
import os
from threading import Timer

import pandas as pd
import pytest

from tsfm_lab.benchmark.control import (
    BenchmarkCaseSpec,
    BenchmarkSpec,
    ExperimentSpec,
    SystemUnderTestSpec,
    materialize_experiment_plan,
)
from tsfm_lab.benchmark.dispatch import execute_plan_cell, forecast_job_from_plan_cell
from tsfm_lab.core.forecast_artifact import forecast_result_artifact_bytes
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.evaluation.plan import EvaluationPlan, MetricSpec
from tsfm_lab.execution import (
    CancellationToken,
    ExecutionBackendError,
    ExecutionCancelledError,
    ExecutionContext,
    ExecutionCoordinator,
    ExecutionProvider,
    ExecutionTimeoutError,
    InProcessProvider,
    ProviderDescriptor,
    ProviderKind,
    PythonSubprocessProvider,
    UnsupportedExecutionPolicyError,
)
from tsfm_lab.execution.worker import execute_envelope
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.runtime.codec import forecast_request_to_dict
from tsfm_lab.runtime.events import RunEventType
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _request(*, horizon: int = 2) -> ForecastRequest:
    history = pd.DataFrame({"y": [1.0, 2.0, 3.0]})
    return ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(
            target_start_index=3,
            timestamp="2026-01-01T03:00:00",
        ),
        series_key=(),
        horizon=horizon,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=history,
        history_available=pd.DataFrame({"y": [True, True, True]}, dtype=bool),
        future_known=pd.DataFrame(index=range(horizon)),
        static_features={},
    )


def _job(
    *,
    run_id: str = "run-1",
    runtime_policy: RuntimePolicy | None = None,
) -> ForecastJob:
    return ForecastJob(
        run_id=run_id,
        request=_request(),
        model_route=ModelRoute.from_dict("last_value"),
        runtime_policy=runtime_policy or RuntimePolicy(),
    )


def test_provider_selection_does_not_change_job_identity():
    job = _job()
    in_process = InProcessProvider()
    subprocess_provider = PythonSubprocessProvider()

    assert in_process.descriptor.fingerprint() != subprocess_provider.descriptor.fingerprint()
    assert job.job_id == _job().job_id


def test_inprocess_and_subprocess_produce_identical_canonical_forecast_artifacts():
    job = _job()
    in_process = InProcessProvider().execute(job, ExecutionContext(attempt=1))
    subprocess_result = PythonSubprocessProvider().execute(
        job,
        ExecutionContext(attempt=1),
    )

    assert forecast_result_artifact_bytes(in_process.forecast) == forecast_result_artifact_bytes(
        subprocess_result.forecast
    )
    subprocess_metadata = json.loads(subprocess_result.metadata_json)
    assert subprocess_metadata["child"]["pid"] != os.getpid()
    assert subprocess_metadata["child"]["job_id"] == job.job_id


def test_subprocess_worker_rejects_tampered_semantic_identity():
    job = _job()
    envelope = {
        "schema_version": 1,
        "job_id": job.job_id,
        "request_fingerprint": job.request_fingerprint,
        "model_route_fingerprint": job.model_route.fingerprint(),
        "runtime_policy_fingerprint": job.runtime_policy.fingerprint(),
        "request": forecast_request_to_dict(job.request),
        "model_route": job.model_route.to_dict(),
        "runtime_policy": job.runtime_policy.to_dict(),
    }
    envelope["job_id"] = "0" * 64

    with pytest.raises(ValueError, match="job_id does not self-verify"):
        execute_envelope(envelope)


def test_inprocess_provider_rejects_hard_timeout():
    job = _job(
        runtime_policy=RuntimePolicy.from_dict(
            "timeout",
            settings={"timeout_seconds": 1.0},
        )
    )
    context = ExecutionContext.from_job(job, attempt=1)

    with pytest.raises(UnsupportedExecutionPolicyError, match="hard timeout"):
        InProcessProvider().execute(job, context)


def test_subprocess_provider_enforces_hard_timeout():
    job = _job(
        runtime_policy=RuntimePolicy.from_dict(
            "tiny-timeout",
            settings={"timeout_seconds": 0.001},
        )
    )
    context = ExecutionContext.from_job(job, attempt=1)

    with pytest.raises(ExecutionTimeoutError, match="exceeded timeout"):
        PythonSubprocessProvider(poll_interval_seconds=0.001).execute(job, context)


def test_subprocess_provider_honors_cancellation():
    job = _job()
    token = CancellationToken()
    timer = Timer(0.001, token.cancel)
    timer.start()
    try:
        with pytest.raises(ExecutionCancelledError, match="cancelled"):
            PythonSubprocessProvider(poll_interval_seconds=0.001).execute(
                job,
                ExecutionContext(attempt=1, cancellation_token=token),
            )
    finally:
        timer.cancel()


def test_coordinator_commits_provider_success_into_v010_truth(tmp_path):
    store = FileRunStore(tmp_path / "runs")
    job = _job()
    store.start_run(job.run_id)
    store.schedule_job(job)
    provider = InProcessProvider()
    result = ExecutionCoordinator(store, provider).execute_job(job)

    state = store.load_state(job.run_id)
    assert state.jobs[job.job_id].status is JobStatus.COMMITTED
    assert store.read_artifact(job.run_id, job.job_id, name="forecast.json") == (
        forecast_result_artifact_bytes(result.forecast)
    )
    completed = next(
        event
        for event in store.read_events(job.run_id)
        if event.event_type is RunEventType.FORECAST_COMPLETED
    )
    assert completed.payload["provider_fingerprint"] == provider.descriptor.fingerprint()


class _FailingProvider(ExecutionProvider):
    @property
    def descriptor(self) -> ProviderDescriptor:
        return ProviderDescriptor.current_python(
            provider_name="failing-test-provider",
            provider_kind=ProviderKind.IN_PROCESS,
        )

    def execute(self, job: ForecastJob, context: ExecutionContext):
        raise ExecutionBackendError("synthetic backend failure")


def test_coordinator_records_provider_failure_as_failed_attempt(tmp_path):
    store = FileRunStore(tmp_path / "runs")
    job = _job()
    store.start_run(job.run_id)
    store.schedule_job(job)

    with pytest.raises(ExecutionBackendError, match="synthetic backend failure"):
        ExecutionCoordinator(store, _FailingProvider()).execute_job(job)

    state = store.load_state(job.run_id)
    assert state.jobs[job.job_id].status is JobStatus.FAILED
    assert state.jobs[job.job_id].last_error == {
        "error_type": "ExecutionBackendError",
        "message": "synthetic backend failure",
    }


def _plan():
    dataset_spec = DatasetSpec(
        dataset_id="execution-toy",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
        data_revision="rev-1",
    )
    task = ForecastTaskSpec(
        task_id="execution-task",
        dataset=dataset_spec,
        horizon=1,
        context_length=2,
    )
    case = BenchmarkCaseSpec(
        case_id="execution-case",
        task=task,
        protocol=RollingOriginProtocol.single_holdout(),
        evaluation_plan=EvaluationPlan(
            metrics=(MetricSpec.from_dict("mae"),),
            plan_name="mae-only",
        ),
    )
    benchmark = BenchmarkSpec(
        benchmark_id="execution-benchmark",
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
    dataset = ForecastDataset(
        spec=dataset_spec,
        frame=pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=4, freq="h"),
                "y": [0.0, 1.0, 2.0, 3.0],
            }
        ),
    )
    return materialize_experiment_plan(experiment, {case.case_id: dataset})


def test_v012_plan_cell_reconstructs_and_executes_exact_expected_job(tmp_path):
    plan = _plan()
    cell = plan.cells[0]
    job = forecast_job_from_plan_cell(plan, cell.cell_id, run_id="run-plan")
    assert job.job_id == cell.expected_job_id

    store = FileRunStore(tmp_path / "runs")
    store.start_run("run-plan")
    coordinator = ExecutionCoordinator(store, InProcessProvider())
    execute_plan_cell(
        plan,
        cell.cell_id,
        run_id="run-plan",
        coordinator=coordinator,
    )

    state = store.load_state("run-plan")
    assert state.jobs[cell.expected_job_id].status is JobStatus.COMMITTED
