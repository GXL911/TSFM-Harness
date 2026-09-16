import pandas as pd
import pytest

from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.events import RunEvent, RunEventType
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.state import RunState, apply_event
from tsfm_lab.tasks.origin import ForecastOrigin


def _job() -> ForecastJob:
    request = ForecastRequest(
        task_fingerprint="task-fingerprint-001",
        origin=ForecastOrigin(
            target_start_index=4,
            timestamp="2026-01-01T04:00:00",
            origin_id="origin-4",
        ),
        series_key=("DE",),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="1h",
        target_columns=("y",),
        past_covariates=("load",),
        future_covariates=("calendar",),
        static_feature_names=("zone",),
        history=pd.DataFrame(
            {
                "y": [1.0, 2.0, 3.0, 4.0],
                "load": [10.0, 11.0, float("nan"), float("nan")],
                "calendar": [20.0, 21.0, 22.0, 23.0],
            }
        ),
        history_available=pd.DataFrame(
            {
                "y": [True, True, True, True],
                "load": [True, True, False, False],
                "calendar": [True, True, True, True],
            },
            dtype=bool,
        ),
        future_known=pd.DataFrame({"calendar": [24.0, 25.0]}),
        static_features={"zone": "DE"},
    )
    return ForecastJob(
        run_id="run-identity",
        request=request,
        model_route=ModelRoute.from_dict(
            "chronos2_direct",
            model_id="amazon/chronos-2",
            adapter_kwargs={"device": "cpu"},
        ),
        runtime_policy=RuntimePolicy.from_dict(
            "local-default",
            settings={"max_attempts": 2},
        ),
    )


def _running_state(run_id: str) -> RunState:
    state = RunState(run_id=run_id)
    apply_event(
        state,
        RunEvent.create(
            sequence=1,
            run_id=run_id,
            event_type=RunEventType.RUN_STARTED,
            payload={"purpose": "identity-test"},
            occurred_at_utc="2026-09-17T00:00:00Z",
        ),
    )
    return state


def _schedule_payload(job: ForecastJob) -> dict:
    return {
        **job.schedule_payload(),
        "request_relative_path": f"requests/{job.job_id}.json",
    }


def test_job_scheduled_accepts_self_consistent_identity():
    job = _job()
    state = _running_state(job.run_id)
    event = RunEvent.create(
        sequence=2,
        run_id=job.run_id,
        event_type=RunEventType.JOB_SCHEDULED,
        job_id=job.job_id,
        payload=_schedule_payload(job),
        occurred_at_utc="2026-09-17T00:00:01Z",
    )

    apply_event(state, event)

    assert state.jobs[job.job_id].request_fingerprint == job.request_fingerprint


def test_job_scheduled_rejects_job_id_that_does_not_match_payload():
    job = _job()
    state = _running_state(job.run_id)
    event = RunEvent.create(
        sequence=2,
        run_id=job.run_id,
        event_type=RunEventType.JOB_SCHEDULED,
        job_id="wrong-job-id",
        payload=_schedule_payload(job),
        occurred_at_utc="2026-09-17T00:00:01Z",
    )

    with pytest.raises(ValueError, match="job_id does not match semantic identity"):
        apply_event(state, event)


def test_job_scheduled_rejects_model_route_fingerprint_mismatch():
    job = _job()
    state = _running_state(job.run_id)
    payload = _schedule_payload(job)
    payload["model_route"]["model_name"] = "timesfm"
    event = RunEvent.create(
        sequence=2,
        run_id=job.run_id,
        event_type=RunEventType.JOB_SCHEDULED,
        job_id=job.job_id,
        payload=payload,
        occurred_at_utc="2026-09-17T00:00:01Z",
    )

    with pytest.raises(ValueError, match="model_route does not match"):
        apply_event(state, event)


def test_job_scheduled_rejects_noncanonical_request_path():
    job = _job()
    state = _running_state(job.run_id)
    payload = _schedule_payload(job)
    payload["request_relative_path"] = "requests/other-job.json"
    event = RunEvent.create(
        sequence=2,
        run_id=job.run_id,
        event_type=RunEventType.JOB_SCHEDULED,
        job_id=job.job_id,
        payload=payload,
        occurred_at_utc="2026-09-17T00:00:01Z",
    )

    with pytest.raises(ValueError, match="request_relative_path"):
        apply_event(state, event)
