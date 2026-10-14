from __future__ import annotations

import json

import pandas as pd
import pytest

from tsfm_lab.adapters.capabilities import AdapterCapabilityError
from tsfm_lab.execution import (
    ExecutionBackendError,
    ExecutionContext,
    ExecutionCoordinator,
    ExecutionPersistenceError,
    ExecutionProvider,
    ExecutionResult,
    ExecutionTimeoutError,
    InProcessProvider,
    ProviderDescriptor,
    ProviderKind,
    PythonSubprocessProvider,
)
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.origin import ForecastOrigin


def _request_with_past_covariate() -> ForecastRequest:
    return ForecastRequest(
        task_fingerprint="b" * 64,
        origin=ForecastOrigin(target_start_index=3),
        series_key=(),
        horizon=1,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=("x",),
        future_covariates=(),
        static_feature_names=(),
        history=pd.DataFrame({"y": [1.0, 2.0, 3.0], "x": [4.0, 5.0, 6.0]}),
        history_available=pd.DataFrame(
            {"y": [True, True, True], "x": [True, True, True]},
            dtype=bool,
        ),
        future_known=pd.DataFrame(index=range(1)),
        static_features={},
    )


def _simple_job(
    *,
    run_id: str = "run-fail-closed",
    model_name: str = "last_value",
    runtime_policy: RuntimePolicy | None = None,
) -> ForecastJob:
    request = ForecastRequest(
        task_fingerprint="c" * 64,
        origin=ForecastOrigin(target_start_index=3),
        series_key=(),
        horizon=1,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=pd.DataFrame({"y": [1.0, 2.0, 3.0]}),
        history_available=pd.DataFrame({"y": [True, True, True]}, dtype=bool),
        future_known=pd.DataFrame(index=range(1)),
        static_features={},
    )
    return ForecastJob(
        run_id=run_id,
        request=request,
        model_route=ModelRoute.from_dict(model_name),
        runtime_policy=runtime_policy or RuntimePolicy(),
    )


def test_adapter_capability_preflight_rejects_covariate_semantics():
    job = ForecastJob(
        run_id="run-covariate",
        request=_request_with_past_covariate(),
        model_route=ModelRoute.from_dict("last_value"),
    )

    with pytest.raises(
        ExecutionBackendError,
        match="past covariates are unsupported",
    ) as exc_info:
        InProcessProvider().execute(job, ExecutionContext(attempt=1))

    assert isinstance(exc_info.value.__cause__, AdapterCapabilityError)


def test_subprocess_unknown_backend_fails_explicitly():
    job = _simple_job(model_name="does-not-exist")

    with pytest.raises(ExecutionBackendError, match="Unknown model_name"):
        PythonSubprocessProvider().execute(job, ExecutionContext(attempt=1))


def test_subprocess_result_binds_actual_child_environment():
    job = _simple_job()
    result = PythonSubprocessProvider().execute(job, ExecutionContext(attempt=1))
    metadata = json.loads(result.metadata_json)

    assert result.provider.python_executable == metadata["child"]["python_executable"]
    assert result.provider.python_version == metadata["child"]["python_version"]
    assert result.provider.platform == metadata["child"]["platform"]
    assert result.provider.harness_version == metadata["child"]["harness_version"]


def test_coordinator_records_subprocess_timeout_as_failed_attempt(tmp_path):
    policy = RuntimePolicy.from_dict(
        "timeout",
        settings={"timeout_seconds": 0.001},
    )
    job = _simple_job(runtime_policy=policy)
    store = FileRunStore(tmp_path / "runs")
    store.start_run(job.run_id)
    store.schedule_job(job)

    with pytest.raises(ExecutionTimeoutError):
        ExecutionCoordinator(
            store,
            PythonSubprocessProvider(poll_interval_seconds=0.001),
        ).execute_job(job)

    state = store.load_state(job.run_id)
    assert state.jobs[job.job_id].status is JobStatus.FAILED
    assert state.jobs[job.job_id].last_error["error_type"] == "ExecutionTimeoutError"


class _AlwaysFailProvider(ExecutionProvider):
    @property
    def descriptor(self) -> ProviderDescriptor:
        return ProviderDescriptor.current_python(
            provider_name="always-fail",
            provider_kind=ProviderKind.IN_PROCESS,
        )

    def execute(self, job: ForecastJob, context: ExecutionContext) -> ExecutionResult:
        raise ExecutionBackendError("provider failed")


class _BrokenFailureStore(FileRunStore):
    def record_job_failed(self, *args, **kwargs):
        raise OSError("cannot persist failure event")


def test_coordinator_does_not_silently_swallow_failure_persistence_errors(tmp_path):
    job = _simple_job()
    store = _BrokenFailureStore(tmp_path / "runs")
    store.start_run(job.run_id)
    store.schedule_job(job)

    with pytest.raises(ExecutionPersistenceError, match="could not be durably persisted"):
        ExecutionCoordinator(store, _AlwaysFailProvider()).execute_job(job)
