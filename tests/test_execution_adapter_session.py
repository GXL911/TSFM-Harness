from __future__ import annotations

import json
from collections import defaultdict

import numpy as np
import pandas as pd

from tsfm_lab.adapters.baselines import LastValueForecaster
from tsfm_lab.core.forecast_artifact import forecast_result_artifact_bytes
from tsfm_lab.execution.adapter import ForecastAdapterSession, execute_forecast_request
from tsfm_lab.execution.contracts import ExecutionContext
from tsfm_lab.execution.coordinator import ExecutionCoordinator
from tsfm_lab.execution.providers import InProcessProvider
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.events import RunEventType
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.state import JobStatus
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.origin import ForecastOrigin


def _request(seed: int = 0) -> ForecastRequest:
    base = float(seed * 10)
    return ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(
            target_start_index=3,
            timestamp=f"2026-01-{seed + 1:02d}T03:00:00+00:00",
        ),
        series_key=(),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=pd.DataFrame({"y": [base + 1.0, base + 2.0, base + 3.0]}),
        history_available=pd.DataFrame({"y": [True, True, True]}, dtype=bool),
        future_known=pd.DataFrame(index=range(2)),
        static_features={},
    )


class _CountingLastValueForecaster(LastValueForecaster):
    def __init__(self, label: str, calls: dict[str, list[str]]) -> None:
        super().__init__()
        self._label = label
        self._calls = calls

    def load(self):
        self._calls["load"].append(self._label)
        return self

    def unload(self) -> None:
        self._calls["unload"].append(self._label)

    def forecast(self, X: np.ndarray, quantiles: list[float], pred_len: int):
        self._calls["forecast"].append(self._label)
        return super().forecast(X=X, quantiles=quantiles, pred_len=pred_len)


def _counting_factory(calls: dict[str, list[str]]):
    def factory(model_name: str, **kwargs):
        label = str(kwargs.get("variant", "default"))
        calls["factory"].append(label)
        return _CountingLastValueForecaster(label, calls)

    return factory


def test_session_loads_same_route_once_and_unloads_once() -> None:
    calls: dict[str, list[str]] = defaultdict(list)
    route = ModelRoute.from_dict(
        "last_value",
        adapter_kwargs={"variant": "A"},
    )
    session = ForecastAdapterSession(
        forecaster_factory=_counting_factory(calls),
        session_id="session-A",
    )

    executions = [session.execute(_request(seed), route) for seed in range(3)]

    assert calls["factory"] == ["A"]
    assert calls["load"] == ["A"]
    assert calls["forecast"] == ["A", "A", "A"]
    assert [item.cache_hit for item in executions] == [False, True, True]
    assert all(item.session_id == "session-A" for item in executions)
    assert session.cached_route_fingerprints == (route.fingerprint(),)

    session.close()
    assert calls["unload"] == ["A"]


def test_session_caches_distinct_model_routes_independently() -> None:
    calls: dict[str, list[str]] = defaultdict(list)
    route_a = ModelRoute.from_dict("last_value", adapter_kwargs={"variant": "A"})
    route_b = ModelRoute.from_dict("last_value", adapter_kwargs={"variant": "B"})
    session = ForecastAdapterSession(
        forecaster_factory=_counting_factory(calls),
        session_id="multi-route",
    )

    for route in (route_a, route_a, route_b, route_a):
        session.execute(_request(), route)

    assert calls["factory"] == ["A", "B"]
    assert calls["load"] == ["A", "B"]
    assert calls["forecast"] == ["A", "A", "B", "A"]

    session.close()
    assert sorted(calls["unload"]) == ["A", "B"]


def test_persistent_session_is_artifact_equivalent_to_one_shot_execution() -> None:
    request = _request()
    route = ModelRoute.from_dict("last_value")

    one_shot = execute_forecast_request(request, route)
    with ForecastAdapterSession(session_id="equivalence") as session:
        persistent = session.execute(request, route).forecast

    assert forecast_result_artifact_bytes(persistent) == forecast_result_artifact_bytes(
        one_shot
    )


def test_provider_session_reuse_preserves_independent_durable_job_truth(tmp_path) -> None:
    calls: dict[str, list[str]] = defaultdict(list)
    route = ModelRoute.from_dict("last_value", adapter_kwargs={"variant": "A"})
    session = ForecastAdapterSession(
        forecaster_factory=_counting_factory(calls),
        session_id="provider-session",
    )
    provider = InProcessProvider(adapter_session=session)

    run_id = "persistent-run"
    jobs = tuple(
        ForecastJob(
            run_id=run_id,
            request=_request(seed),
            model_route=route,
            runtime_policy=RuntimePolicy(),
        )
        for seed in range(2)
    )
    assert jobs[0].job_id != jobs[1].job_id

    store = FileRunStore(tmp_path / "runs")
    store.start_run(run_id)
    coordinator = ExecutionCoordinator(store, provider)
    for job in jobs:
        coordinator.schedule_job(job)

    results = tuple(coordinator.execute_job(job) for job in jobs)

    assert calls["factory"] == ["A"]
    assert calls["load"] == ["A"]
    assert calls["forecast"] == ["A", "A"]

    metadata = [json.loads(result.metadata_json)["adapter_session"] for result in results]
    assert [item["cache_hit"] for item in metadata] == [False, True]
    assert all(item["session_id"] == "provider-session" for item in metadata)
    assert all(item["model_route_fingerprint"] == route.fingerprint() for item in metadata)

    state = store.load_state(run_id)
    events = store.read_events(run_id)
    expected_job_events = [
        RunEventType.JOB_SCHEDULED,
        RunEventType.JOB_STARTED,
        RunEventType.FORECAST_COMPLETED,
        RunEventType.ARTIFACT_COMMITTED,
        RunEventType.JOB_COMMITTED,
    ]
    for job, result in zip(jobs, results):
        assert state.jobs[job.job_id].status is JobStatus.COMMITTED
        assert [
            event.event_type for event in events if event.job_id == job.job_id
        ] == expected_job_events
        assert store.read_artifact(
            run_id,
            job.job_id,
            name="forecast.json",
        ) == forecast_result_artifact_bytes(result.forecast)

    provider.close()
    assert calls["unload"] == ["A"]
