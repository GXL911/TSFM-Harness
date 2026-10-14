from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from tsfm_lab.runtime.events import RunEvent, RunEventType
from tsfm_lab.runtime.job import validate_scheduled_job_identity


class RunStatus(str, Enum):
    NEW = "new"
    RUNNING = "running"
    COMPLETED = "completed"


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED_UNCOMMITTED = "succeeded_uncommitted"
    FAILED = "failed"
    COMMITTED = "committed"


@dataclass(frozen=True)
class ArtifactRecord:
    name: str
    relative_path: str
    sha256: str
    size_bytes: int
    attempt: int


@dataclass
class JobState:
    job_id: str
    status: JobStatus
    task_fingerprint: str
    request_fingerprint: str
    model_route_fingerprint: str
    runtime_policy_fingerprint: str
    schedule_payload: dict[str, Any]
    attempts: int = 0
    artifacts: list[ArtifactRecord] = field(default_factory=list)
    last_error: dict[str, Any] | None = None

    def current_attempt_artifacts(self) -> tuple[ArtifactRecord, ...]:
        return tuple(record for record in self.artifacts if record.attempt == self.attempts)


@dataclass
class RunState:
    run_id: str
    status: RunStatus = RunStatus.NEW
    last_sequence: int = 0
    jobs: dict[str, JobState] = field(default_factory=dict)
    run_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def committed_job_ids(self) -> tuple[str, ...]:
        return tuple(
            job_id
            for job_id, job in self.jobs.items()
            if job.status is JobStatus.COMMITTED
        )

    @property
    def resumable_job_ids(self) -> tuple[str, ...]:
        """Return all scheduled jobs that are not durably committed."""

        return tuple(
            job_id
            for job_id, job in self.jobs.items()
            if job.status is not JobStatus.COMMITTED
        )


def _require_job_id(event: RunEvent) -> str:
    if event.job_id is None:
        raise ValueError(f"{event.event_type.value} requires job_id.")
    return event.job_id


def _require_payload_fields(event: RunEvent, fields: set[str]) -> None:
    missing = sorted(fields - set(event.payload))
    if missing:
        raise ValueError(
            f"{event.event_type.value} payload is missing required fields: {missing}."
        )


def _require_attempt(event: RunEvent, job: JobState) -> int:
    _require_payload_fields(event, {"attempt"})
    attempt = event.payload["attempt"]
    if type(attempt) is not int or attempt < 1:
        raise ValueError("event attempt must be a positive integer.")
    if attempt != job.attempts:
        raise ValueError(
            f"event attempt={attempt} does not match current attempt={job.attempts}."
        )
    return attempt


def validate_event(state: RunState, event: RunEvent) -> None:
    """Validate one transition without mutating the projection state."""

    if not isinstance(state, RunState):
        raise TypeError("state must be a RunState.")
    if not isinstance(event, RunEvent):
        raise TypeError("event must be a RunEvent.")
    if event.run_id != state.run_id:
        raise ValueError("event run_id does not match state run_id.")
    if event.sequence != state.last_sequence + 1:
        raise ValueError(
            f"event sequence must be contiguous: expected {state.last_sequence + 1}, "
            f"got {event.sequence}."
        )
    if state.status is RunStatus.COMPLETED:
        raise ValueError("completed runs cannot accept additional events.")

    event_type = event.event_type
    if event_type is RunEventType.RUN_STARTED:
        if state.status is not RunStatus.NEW or state.last_sequence != 0:
            raise ValueError("run_started must be the first event.")
        if event.job_id is not None:
            raise ValueError("run_started must not have job_id.")
        return

    if event_type is RunEventType.JOB_SCHEDULED:
        if state.status is not RunStatus.RUNNING:
            raise ValueError("jobs can only be scheduled in a running run.")
        job_id = _require_job_id(event)
        if job_id in state.jobs:
            raise ValueError(f"job {job_id!r} is already scheduled.")
        _require_payload_fields(
            event,
            {
                "task_fingerprint",
                "request_fingerprint",
                "series_key",
                "origin",
                "model_route_fingerprint",
                "runtime_policy_fingerprint",
                "model_route",
                "runtime_policy",
                "request_relative_path",
            },
        )
        validate_scheduled_job_identity(job_id, event.payload)
        return

    if event_type is RunEventType.JOB_STARTED:
        job_id = _require_job_id(event)
        job = state.jobs.get(job_id)
        if job is None:
            raise ValueError(f"job {job_id!r} was not scheduled.")
        if job.status not in {JobStatus.PENDING, JobStatus.FAILED}:
            raise ValueError(f"cannot start job from status {job.status.value!r}.")
        _require_payload_fields(event, {"attempt"})
        attempt = event.payload["attempt"]
        if type(attempt) is not int or attempt != job.attempts + 1:
            raise ValueError(
                f"job_started attempt must be {job.attempts + 1}, got {attempt!r}."
            )
        return

    if event_type is RunEventType.FORECAST_COMPLETED:
        job_id = _require_job_id(event)
        job = state.jobs.get(job_id)
        if job is None:
            raise ValueError(f"job {job_id!r} was not scheduled.")
        if job.status is not JobStatus.RUNNING:
            raise ValueError("forecast_completed requires a running job.")
        _require_attempt(event, job)
        return

    if event_type is RunEventType.ARTIFACT_COMMITTED:
        job_id = _require_job_id(event)
        job = state.jobs.get(job_id)
        if job is None:
            raise ValueError(f"job {job_id!r} was not scheduled.")
        if job.status is not JobStatus.SUCCEEDED_UNCOMMITTED:
            raise ValueError("artifact_committed requires succeeded_uncommitted job state.")
        attempt = _require_attempt(event, job)
        _require_payload_fields(event, {"name", "relative_path", "sha256", "size_bytes"})
        name = event.payload["name"]
        relative_path = event.payload["relative_path"]
        digest = event.payload["sha256"]
        size_bytes = event.payload["size_bytes"]
        if not isinstance(name, str) or not name:
            raise ValueError("artifact name must be a non-empty string.")
        if not isinstance(relative_path, str) or not relative_path:
            raise ValueError("artifact relative_path must be a non-empty string.")
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("artifact sha256 must be a 64-character hex digest.")
        try:
            int(digest, 16)
        except ValueError as exc:
            raise ValueError("artifact sha256 must be hexadecimal.") from exc
        if type(size_bytes) is not int or size_bytes < 0:
            raise ValueError("artifact size_bytes must be a non-negative integer.")
        if any(
            record.attempt == attempt and record.name == name
            for record in job.artifacts
        ):
            raise ValueError(
                f"artifact {name!r} is already committed for attempt {attempt}."
            )
        return

    if event_type is RunEventType.JOB_FAILED:
        job_id = _require_job_id(event)
        job = state.jobs.get(job_id)
        if job is None:
            raise ValueError(f"job {job_id!r} was not scheduled.")
        if job.status not in {JobStatus.RUNNING, JobStatus.SUCCEEDED_UNCOMMITTED}:
            raise ValueError(f"cannot fail job from status {job.status.value!r}.")
        _require_attempt(event, job)
        _require_payload_fields(event, {"error_type", "message"})
        return

    if event_type is RunEventType.JOB_COMMITTED:
        job_id = _require_job_id(event)
        job = state.jobs.get(job_id)
        if job is None:
            raise ValueError(f"job {job_id!r} was not scheduled.")
        if job.status is not JobStatus.SUCCEEDED_UNCOMMITTED:
            raise ValueError("job_committed requires succeeded_uncommitted job state.")
        _require_attempt(event, job)
        if not job.current_attempt_artifacts():
            raise ValueError("job_committed requires at least one durable artifact.")
        return

    if event_type is RunEventType.RUN_COMPLETED:
        if event.job_id is not None:
            raise ValueError("run_completed must not have job_id.")
        if not state.jobs:
            raise ValueError("cannot complete a run with no scheduled jobs.")
        uncommitted = [
            job_id
            for job_id, job in state.jobs.items()
            if job.status is not JobStatus.COMMITTED
        ]
        if uncommitted:
            raise ValueError(
                "run_completed requires all jobs to be committed; "
                f"uncommitted={uncommitted}."
            )
        return

    raise ValueError(f"unsupported event type: {event_type!r}")


def apply_event(state: RunState, event: RunEvent) -> RunState:
    """Validate and apply one event to the mutable projection state."""

    validate_event(state, event)
    event_type = event.event_type

    if event_type is RunEventType.RUN_STARTED:
        state.status = RunStatus.RUNNING
        state.run_payload = dict(event.payload)

    elif event_type is RunEventType.JOB_SCHEDULED:
        job_id = _require_job_id(event)
        state.jobs[job_id] = JobState(
            job_id=job_id,
            status=JobStatus.PENDING,
            task_fingerprint=str(event.payload["task_fingerprint"]),
            request_fingerprint=str(event.payload["request_fingerprint"]),
            model_route_fingerprint=str(event.payload["model_route_fingerprint"]),
            runtime_policy_fingerprint=str(event.payload["runtime_policy_fingerprint"]),
            schedule_payload=dict(event.payload),
        )

    elif event_type is RunEventType.JOB_STARTED:
        job = state.jobs[_require_job_id(event)]
        job.attempts = int(event.payload["attempt"])
        job.status = JobStatus.RUNNING
        job.last_error = None

    elif event_type is RunEventType.FORECAST_COMPLETED:
        state.jobs[_require_job_id(event)].status = JobStatus.SUCCEEDED_UNCOMMITTED

    elif event_type is RunEventType.ARTIFACT_COMMITTED:
        job = state.jobs[_require_job_id(event)]
        job.artifacts.append(
            ArtifactRecord(
                name=str(event.payload["name"]),
                relative_path=str(event.payload["relative_path"]),
                sha256=str(event.payload["sha256"]),
                size_bytes=int(event.payload["size_bytes"]),
                attempt=int(event.payload["attempt"]),
            )
        )

    elif event_type is RunEventType.JOB_FAILED:
        job = state.jobs[_require_job_id(event)]
        job.status = JobStatus.FAILED
        job.last_error = {
            "error_type": event.payload["error_type"],
            "message": event.payload["message"],
        }

    elif event_type is RunEventType.JOB_COMMITTED:
        state.jobs[_require_job_id(event)].status = JobStatus.COMMITTED

    elif event_type is RunEventType.RUN_COMPLETED:
        state.status = RunStatus.COMPLETED

    state.last_sequence = event.sequence
    return state


def rebuild_run_state(run_id: str, events: Iterable[RunEvent]) -> RunState:
    """Rebuild run state exclusively from an ordered event stream."""

    state = RunState(run_id=run_id)
    for event in events:
        apply_event(state, event)
    return state
