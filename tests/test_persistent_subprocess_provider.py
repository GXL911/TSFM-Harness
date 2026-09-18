from __future__ import annotations

import json

import pandas as pd
import pytest

from tsfm_lab.core.forecast_artifact import forecast_result_artifact_bytes
from tsfm_lab.execution.contracts import ExecutionBackendError, ExecutionContext, ExecutionTimeoutError
from tsfm_lab.execution.persistent import PersistentPythonSubprocessProvider
from tsfm_lab.execution.providers import PythonSubprocessProvider
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.tasks.origin import ForecastOrigin


def _request(seed: int = 0) -> ForecastRequest:
    base = float(seed * 10)
    return ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(target_start_index=4, timestamp="2026-01-01T04:00:00+00:00"),
        series_key=(),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=pd.DataFrame({"y": [base + 1.0, base + 2.0, base + 3.0, base + 4.0]}),
        history_available=pd.DataFrame({"y": [True, True, True, True]}, dtype=bool),
        future_known=pd.DataFrame(index=range(2)),
        static_features={},
    )


def _job(seed: int, route: ModelRoute, policy: RuntimePolicy | None = None) -> ForecastJob:
    return ForecastJob(
        run_id="persistent-subprocess-run",
        request=_request(seed),
        model_route=route,
        runtime_policy=policy or RuntimePolicy(),
    )


def _worker_session(result):
    return json.loads(result.metadata_json)["worker_session"]


def test_persistent_worker_reuses_process_and_adapter_session() -> None:
    route = ModelRoute.from_dict("last_value")
    provider = PersistentPythonSubprocessProvider(poll_interval_seconds=0.01)
    try:
        first = provider.execute(_job(0, route), ExecutionContext(attempt=1))
        second = provider.execute(_job(1, route), ExecutionContext(attempt=1))
        first_meta = _worker_session(first)
        second_meta = _worker_session(second)

        assert first_meta["pid"] == second_meta["pid"]
        assert first_meta["adapter_session_id"] == second_meta["adapter_session_id"]
        assert [first_meta["cache_hit"], second_meta["cache_hit"]] == [False, True]

        one_shot = PythonSubprocessProvider(poll_interval_seconds=0.01).execute(
            _job(0, route),
            ExecutionContext(attempt=1),
        )
        assert forecast_result_artifact_bytes(first.forecast) == forecast_result_artifact_bytes(
            one_shot.forecast
        )
    finally:
        provider.close()


def test_persistent_worker_caches_distinct_routes_in_one_process() -> None:
    last_value = ModelRoute.from_dict("last_value")
    seasonal = ModelRoute.from_dict(
        "seasonal_naive",
        adapter_kwargs={"seasonal_period": 2},
    )
    provider = PersistentPythonSubprocessProvider(poll_interval_seconds=0.01)
    try:
        first = provider.execute(_job(0, last_value), ExecutionContext(attempt=1))
        second = provider.execute(_job(0, seasonal), ExecutionContext(attempt=1))
        third = provider.execute(_job(1, last_value), ExecutionContext(attempt=1))

        metas = [_worker_session(result) for result in (first, second, third)]
        assert len({meta["pid"] for meta in metas}) == 1
        assert [meta["cache_hit"] for meta in metas] == [False, False, True]
    finally:
        provider.close()


def test_backend_failure_invalidates_worker_and_next_job_restarts_cleanly() -> None:
    good_route = ModelRoute.from_dict("last_value")
    bad_route = ModelRoute.from_dict("does-not-exist")
    provider = PersistentPythonSubprocessProvider(poll_interval_seconds=0.01)
    try:
        first = provider.execute(_job(0, good_route), ExecutionContext(attempt=1))
        first_session = _worker_session(first)["adapter_session_id"]

        with pytest.raises(ExecutionBackendError):
            provider.execute(_job(0, bad_route), ExecutionContext(attempt=1))
        assert provider.worker_pid is None

        restarted = provider.execute(_job(1, good_route), ExecutionContext(attempt=1))
        restarted_meta = _worker_session(restarted)
        assert restarted_meta["adapter_session_id"] != first_session
        assert restarted_meta["cache_hit"] is False
    finally:
        provider.close()


def test_timeout_invalidates_persistent_worker_session() -> None:
    route = ModelRoute.from_dict("last_value")
    provider = PersistentPythonSubprocessProvider(poll_interval_seconds=0.01)
    try:
        first = provider.execute(_job(0, route), ExecutionContext(attempt=1))
        first_session = _worker_session(first)["adapter_session_id"]

        timeout_policy = RuntimePolicy.from_dict(
            "tiny-timeout",
            settings={"timeout_seconds": 0.000001},
        )
        timeout_job = _job(1, route, timeout_policy)
        with pytest.raises(ExecutionTimeoutError):
            provider.execute(
                timeout_job,
                ExecutionContext.from_job(timeout_job, attempt=1),
            )
        assert provider.worker_pid is None

        restarted = provider.execute(_job(2, route), ExecutionContext(attempt=1))
        restarted_meta = _worker_session(restarted)
        assert restarted_meta["adapter_session_id"] != first_session
        assert restarted_meta["cache_hit"] is False
    finally:
        provider.close()
