import json
from pathlib import Path

import pandas as pd
import pytest

from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.codec import canonical_request_json, forecast_request_fingerprint
from tsfm_lab.runtime.events import RunEvent, RunEventType
from tsfm_lab.runtime.job import ForecastJob, ModelRoute, RuntimePolicy
from tsfm_lab.runtime.state import JobStatus, RunStatus, rebuild_run_state
from tsfm_lab.runtime.store import FileRunStore
from tsfm_lab.tasks.origin import ForecastOrigin


def _request(*, history_first: float = 1.0) -> ForecastRequest:
    history = pd.DataFrame(
        {
            "y": [history_first, 2.0, 3.0, 4.0],
            "load": [10.0, 11.0, float("nan"), float("nan")],
            "calendar": [20.0, 21.0, 22.0, 23.0],
        }
    )
    available = pd.DataFrame(
        {
            "y": [True, True, True, True],
            "load": [True, True, False, False],
            "calendar": [True, True, True, True],
        },
        dtype=bool,
    )
    future_known = pd.DataFrame({"calendar": [24.0, 25.0]})
    return ForecastRequest(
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
        history=history,
        history_available=available,
        future_known=future_known,
        static_features={"zone": "DE"},
    )


def _job(run_id: str = "run-001", *, history_first: float = 1.0) -> ForecastJob:
    return ForecastJob(
        run_id=run_id,
        request=_request(history_first=history_first),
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


def _run_store(tmp_path: Path) -> FileRunStore:
    return FileRunStore(tmp_path / "runs")


def test_request_codec_is_deterministic_round_trip_and_ground_truth_free():
    request = _request()
    canonical = canonical_request_json(request)
    payload = json.loads(canonical)

    assert "evaluation_target" not in canonical
    assert payload["history"]["values"][2][1] is None
    assert payload["history_available"]["values"][2][1] is False

    from tsfm_lab.runtime.codec import forecast_request_from_dict

    restored = forecast_request_from_dict(payload)
    assert canonical_request_json(restored) == canonical
    assert forecast_request_fingerprint(restored) == forecast_request_fingerprint(request)


def test_request_fingerprint_changes_with_model_visible_payload():
    first = _request(history_first=1.0)
    changed = _request(history_first=99.0)

    assert forecast_request_fingerprint(first) != forecast_request_fingerprint(changed)


def test_semantic_job_id_is_deterministic_and_run_independent():
    first = _job("run-a")
    second = _job("run-b")
    changed_request = _job("run-a", history_first=99.0)
    changed_model = ForecastJob(
        run_id="run-a",
        request=_request(),
        model_route=ModelRoute.from_dict("timesfm"),
        runtime_policy=RuntimePolicy.from_dict(
            "local-default",
            settings={"max_attempts": 2},
        ),
    )

    assert first.job_id == second.job_id
    assert first.job_id != changed_request.job_id
    assert first.job_id != changed_model.job_id


def test_run_event_id_detects_tampering():
    event = RunEvent.create(
        sequence=1,
        run_id="run-001",
        event_type=RunEventType.RUN_STARTED,
        payload={"purpose": "test"},
        occurred_at_utc="2026-09-17T00:00:00+08:00",
    )
    raw = event.to_dict()
    raw["payload"]["purpose"] = "tampered"

    with pytest.raises(ValueError, match="event_id"):
        RunEvent.from_dict(raw)


def test_full_durable_job_lifecycle_and_replay(tmp_path: Path):
    store = _run_store(tmp_path)
    job = _job()

    store.start_run(job.run_id, payload={"purpose": "unit-test"})
    store.schedule_job(job)

    persisted = store.load_request(job.run_id, job.job_id)
    assert canonical_request_json(persisted) == canonical_request_json(job.request)

    state = store.load_state(job.run_id)
    assert state.status is RunStatus.RUNNING
    assert state.jobs[job.job_id].status is JobStatus.PENDING
    assert store.resumable_job_ids(job.run_id) == (job.job_id,)

    store.start_job(job.run_id, job.job_id)
    store.record_forecast_completed(
        job.run_id,
        job.job_id,
        payload={"point_shape": [2, 1]},
    )

    # Successful computation is intentionally still resumable.
    state = store.load_state(job.run_id)
    assert state.jobs[job.job_id].status is JobStatus.SUCCEEDED_UNCOMMITTED
    assert store.resumable_job_ids(job.run_id) == (job.job_id,)

    artifact = b'{"point":[1.0,2.0]}\n'
    store.commit_artifact(
        job.run_id,
        job.job_id,
        name="forecast.json",
        data=artifact,
    )
    assert store.read_artifact(
        job.run_id,
        job.job_id,
        name="forecast.json",
    ) == artifact

    store.commit_job(job.run_id, job.job_id)
    state = store.load_state(job.run_id)
    assert state.jobs[job.job_id].status is JobStatus.COMMITTED
    assert store.resumable_job_ids(job.run_id) == ()

    store.complete_run(job.run_id)
    state = store.load_state(job.run_id)
    assert state.status is RunStatus.COMPLETED

    events = store.read_events(job.run_id)
    assert [event.sequence for event in events] == list(range(1, len(events) + 1))
    replayed = rebuild_run_state(job.run_id, events)
    assert replayed.status is RunStatus.COMPLETED
    assert replayed.jobs[job.job_id].status is JobStatus.COMMITTED
    assert replayed.last_sequence == state.last_sequence


def test_forecast_completed_without_commit_is_recovered_and_retried(tmp_path: Path):
    store = _run_store(tmp_path)
    job = _job()
    store.start_run(job.run_id)
    store.schedule_job(job)
    store.start_job(job.run_id, job.job_id)
    store.record_forecast_completed(job.run_id, job.job_id)

    # Simulate a process restart with a new store object over the same files.
    restarted = _run_store(tmp_path)
    assert restarted.load_state(job.run_id).jobs[job.job_id].status is JobStatus.SUCCEEDED_UNCOMMITTED

    recovery_events = restarted.recover_interrupted_jobs(job.run_id)
    assert len(recovery_events) == 1
    state = restarted.load_state(job.run_id)
    assert state.jobs[job.job_id].status is JobStatus.FAILED
    assert state.jobs[job.job_id].attempts == 1
    assert job.job_id in restarted.resumable_job_ids(job.run_id)

    restarted.start_job(job.run_id, job.job_id)
    state = restarted.load_state(job.run_id)
    assert state.jobs[job.job_id].attempts == 2
    assert state.jobs[job.job_id].status is JobStatus.RUNNING

    restarted.record_forecast_completed(job.run_id, job.job_id)
    restarted.commit_artifact(
        job.run_id,
        job.job_id,
        name="forecast.json",
        data=b"attempt-2",
    )
    restarted.commit_job(job.run_id, job.job_id)

    final = restarted.load_state(job.run_id)
    assert final.jobs[job.job_id].status is JobStatus.COMMITTED
    assert final.jobs[job.job_id].current_attempt_artifacts()[0].attempt == 2


def test_run_cannot_complete_until_every_job_is_committed(tmp_path: Path):
    store = _run_store(tmp_path)
    job = _job()
    store.start_run(job.run_id)
    store.schedule_job(job)
    before = len(store.read_events(job.run_id))

    with pytest.raises(ValueError, match="all jobs"):
        store.complete_run(job.run_id)

    assert len(store.read_events(job.run_id)) == before


def test_artifact_integrity_failure_is_detected(tmp_path: Path):
    store = _run_store(tmp_path)
    job = _job()
    store.start_run(job.run_id)
    store.schedule_job(job)
    store.start_job(job.run_id, job.job_id)
    store.record_forecast_completed(job.run_id, job.job_id)
    store.commit_artifact(
        job.run_id,
        job.job_id,
        name="forecast.bin",
        data=b"correct-bytes",
    )

    state = store.load_state(job.run_id)
    record = state.jobs[job.job_id].current_attempt_artifacts()[0]
    artifact_path = (tmp_path / "runs" / job.run_id / record.relative_path)
    artifact_path.write_bytes(b"corrupted")

    with pytest.raises(RuntimeError, match="integrity"):
        store.read_artifact(job.run_id, job.job_id, name="forecast.bin")


def test_duplicate_artifact_event_cannot_overwrite_committed_truth(tmp_path: Path):
    store = _run_store(tmp_path)
    job = _job()
    store.start_run(job.run_id)
    store.schedule_job(job)
    store.start_job(job.run_id, job.job_id)
    store.record_forecast_completed(job.run_id, job.job_id)
    store.commit_artifact(
        job.run_id,
        job.job_id,
        name="forecast.bin",
        data=b"first",
    )

    with pytest.raises(ValueError, match="already committed"):
        store.commit_artifact(
            job.run_id,
            job.job_id,
            name="forecast.bin",
            data=b"second",
        )

    assert store.read_artifact(job.run_id, job.job_id, name="forecast.bin") == b"first"
