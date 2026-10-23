"""Recover durable study facts without retrying recorded model failures."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

from tsfm_lab.core.forecast_artifact import forecast_result_from_artifact_bytes
from tsfm_lab.runtime.codec import forecast_request_fingerprint
from tsfm_lab.runtime.events import RunEventType
from tsfm_lab.runtime.state import JobStatus, RunStatus


@contextmanager
def study_lock(output):
    """One writer per resolved study directory; OS releases the lock on death.

    The stable sibling file stays outside the study/archive. Never unlink it:
    unlinking could give a later process a different inode and a second lock.
    """
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with (output.parent / ("." + output.name + ".lock")).open("a+b", buffering=0) as handle:
        if handle.seek(0, os.SEEK_END) == 0:
            handle.write(b"\0")
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("study is being written by another process") from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def bind_run(store, run_id, payload, jobs):
    """Validate all existing job identities before any inference or recovery."""
    state = store.load_state(run_id)
    if state.status is RunStatus.NEW:
        return
    if state.run_payload != payload:
        raise ValueError("durable run differs from the frozen study")
    expected = {job.job_id: job for job in jobs}
    if not set(state.jobs) <= set(expected):
        raise ValueError("durable jobs differ from the frozen denominator")
    for job_id, saved in state.jobs.items():
        job = expected[job_id]
        if (
            saved.request_fingerprint != job.request_fingerprint
            or saved.model_route_fingerprint != job.model_route.fingerprint()
            or saved.runtime_policy_fingerprint != job.runtime_policy.fingerprint()
            or forecast_request_fingerprint(store.load_request(run_id, job_id))
            != job.request_fingerprint
        ):
            raise ValueError("durable job differs from the frozen request/route/policy")
        for record in saved.current_attempt_artifacts():
            data = store.read_artifact(run_id, job_id, name=record.name)
            if record.name == "forecast.json":
                forecast_result_from_artifact_bytes(data).validate_request_alignment(job.request)


def recover_run(store, run_id, payload):
    state = store.load_state(run_id)
    if state.status is RunStatus.NEW:
        store.start_run(run_id, payload=payload)
        return
    # A crash between ArtifactCommitted and JobCommitted needs no inference.
    # A returned forecast without a durable artifact cannot be reconstructed.
    for job_id, job in list(state.jobs.items()):
        if job.status is JobStatus.SUCCEEDED_UNCOMMITTED and any(
            r.name == "forecast.json" for r in job.current_attempt_artifacts()
        ):
            store.read_artifact(run_id, job_id, name="forecast.json")
            store.commit_job(run_id, job_id)
    store.recover_interrupted_jobs(run_id)


def durable_outcome(store, run_id, job_id):
    """Return cost/failure facts, or None for a never-started job."""
    job = store.load_state(run_id).jobs.get(job_id)
    if job is None or job.status is JobStatus.PENDING:
        return None
    events = [e for e in store.read_events(run_id) if e.job_id == job_id]
    if job.status is JobStatus.COMMITTED:
        event = next(e for e in reversed(events) if e.event_type is RunEventType.FORECAST_COMPLETED)
        return {
            "elapsed_seconds": event.payload["elapsed_seconds"],
            "cache_hit": event.payload["execution_metadata"]["adapter_session"]["cache_hit"],
        }
    if job.status is JobStatus.FAILED:
        event = next(e for e in reversed(events) if e.event_type is RunEventType.JOB_FAILED)
        return {
            "status": "execution_failed",
            "error_type": event.payload["error_type"],
            "error": event.payload["message"],
        }
    raise ValueError("recover interrupted jobs before reconstructing outcomes")


def complete_if_committed(store, run_id, expected_cells):
    state = store.load_state(run_id)
    if state.status is not RunStatus.COMPLETED and len(state.committed_job_ids) == expected_cells:
        store.complete_run(run_id)
