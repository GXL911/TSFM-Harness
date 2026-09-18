from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.codec import (
    canonical_request_json,
    forecast_request_fingerprint,
    forecast_request_from_dict,
)
from tsfm_lab.runtime.events import RunEvent, RunEventType
from tsfm_lab.runtime.job import ForecastJob
from tsfm_lab.runtime.state import (
    JobStatus,
    RunState,
    apply_event,
    rebuild_run_state,
    validate_event,
)

_SAFE_COMPONENT = re.compile(r"^[A-Za-z0-9._-]+$")


def _safe_component(value: str, *, label: str) -> str:
    if not isinstance(value, str) or not value or value in {".", ".."}:
        raise ValueError(f"{label} must be a non-empty safe path component.")
    if not _SAFE_COMPONENT.fullmatch(value):
        raise ValueError(
            f"{label} may contain only letters, digits, '.', '_', and '-': {value!r}."
        )
    return value


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fsync_directory(path: Path) -> None:
    flags = getattr(os, "O_DIRECTORY", 0) | os.O_RDONLY
    try:
        fd = os.open(path, flags)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=path.parent,
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
        _fsync_directory(path.parent)
    finally:
        if temporary_path.exists():
            temporary_path.unlink()


class FileRunStore:
    """Single-writer durable store with an incrementally maintained state projection.

    ``RunEvent`` files remain the canonical execution truth. The in-memory state
    cache is only a projection for the lifetime of one store instance; a fresh
    process/store reconstructs it by replaying durable events once.
    """

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self._state_cache: dict[str, RunState] = {}

    def _run_dir(self, run_id: str) -> Path:
        return self.root / _safe_component(run_id, label="run_id")

    def _events_dir(self, run_id: str) -> Path:
        return self._run_dir(run_id) / "events"

    def _request_path(self, run_id: str, job_id: str) -> Path:
        job_id = _safe_component(job_id, label="job_id")
        return self._run_dir(run_id) / "requests" / f"{job_id}.json"

    def _artifact_path(
        self,
        run_id: str,
        job_id: str,
        *,
        attempt: int,
        name: str,
    ) -> Path:
        job_id = _safe_component(job_id, label="job_id")
        name = _safe_component(name, label="artifact name")
        if type(attempt) is not int or attempt < 1:
            raise ValueError("attempt must be a positive integer.")
        return (
            self._run_dir(run_id)
            / "artifacts"
            / job_id
            / f"attempt-{attempt:04d}"
            / name
        )

    def read_events(self, run_id: str) -> tuple[RunEvent, ...]:
        events_dir = self._events_dir(run_id)
        if not events_dir.exists():
            return ()

        paths = sorted(path for path in events_dir.glob("*.json") if path.is_file())
        events: list[RunEvent] = []
        for expected_sequence, path in enumerate(paths, start=1):
            expected_name = f"{expected_sequence:012d}.json"
            if path.name != expected_name:
                raise RuntimeError(
                    "run event stream is not contiguous; "
                    f"expected {expected_name!r}, found {path.name!r}."
                )
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"cannot read durable event {path}.") from exc
            event = RunEvent.from_dict(raw)
            if event.sequence != expected_sequence:
                raise RuntimeError(
                    f"event file {path.name} contains sequence={event.sequence}."
                )
            if event.run_id != run_id:
                raise RuntimeError(
                    f"event file {path.name} belongs to run_id={event.run_id!r}."
                )
            events.append(event)
        return tuple(events)

    def _state_for_run(self, run_id: str) -> RunState:
        run_id = _safe_component(run_id, label="run_id")
        state = self._state_cache.get(run_id)
        if state is None:
            state = rebuild_run_state(run_id, self.read_events(run_id))
            self._state_cache[run_id] = state
        return state

    def load_state(self, run_id: str) -> RunState:
        """Return the store-owned current projection; callers must treat it as read-only."""

        return self._state_for_run(run_id)

    def reload_state(self, run_id: str) -> RunState:
        """Discard any projection cache and rebuild exclusively from durable events."""

        run_id = _safe_component(run_id, label="run_id")
        state = rebuild_run_state(run_id, self.read_events(run_id))
        self._state_cache[run_id] = state
        return state

    def append_event(
        self,
        run_id: str,
        event_type: RunEventType,
        *,
        job_id: str | None = None,
        payload: dict[str, Any] | None = None,
        occurred_at_utc: str | None = None,
    ) -> RunEvent:
        """Validate, durably append, then increment the cached projection."""

        state = self._state_for_run(run_id)
        sequence = state.last_sequence + 1
        event = RunEvent.create(
            sequence=sequence,
            run_id=run_id,
            event_type=event_type,
            job_id=job_id,
            payload=payload,
            occurred_at_utc=occurred_at_utc,
        )

        # Pure validation must happen before any durable side effect.
        validate_event(state, event)

        event_path = self._events_dir(run_id) / f"{sequence:012d}.json"
        if event_path.exists():
            raise RuntimeError(f"event path already exists: {event_path}.")
        encoded = json.dumps(
            event.to_dict(),
            sort_keys=True,
            indent=2,
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8") + b"\n"
        _atomic_write(event_path, encoded)

        # The durable fact now exists; advance only the derived projection.
        apply_event(state, event)
        return event

    def start_run(self, run_id: str, *, payload: dict[str, Any] | None = None) -> RunEvent:
        return self.append_event(run_id, RunEventType.RUN_STARTED, payload=payload)

    def persist_request(self, job: ForecastJob) -> str:
        """Atomically persist the exact ground-truth-free request for one job."""

        path = self._request_path(job.run_id, job.job_id)
        encoded = canonical_request_json(job.request).encode("utf-8") + b"\n"
        digest = _sha256(encoded.rstrip(b"\n"))
        if digest != job.request_fingerprint:
            raise RuntimeError("request serialization digest does not match job fingerprint.")

        if path.exists():
            existing = path.read_bytes().rstrip(b"\n")
            if _sha256(existing) != job.request_fingerprint:
                raise RuntimeError(
                    f"request path already contains different contents for job {job.job_id}."
                )
            return job.request_fingerprint

        _atomic_write(path, encoded)
        return job.request_fingerprint

    def load_request(self, run_id: str, job_id: str) -> ForecastRequest:
        path = self._request_path(run_id, job_id)
        if not path.exists():
            raise FileNotFoundError(path)
        raw_bytes = path.read_bytes().rstrip(b"\n")
        raw = json.loads(raw_bytes.decode("utf-8"))
        request = forecast_request_from_dict(raw)

        state = self.load_state(run_id)
        job = state.jobs.get(job_id)
        if job is None:
            raise RuntimeError(f"job {job_id!r} is not scheduled in run state.")
        digest = forecast_request_fingerprint(request)
        if digest != job.request_fingerprint:
            raise RuntimeError("persisted request fingerprint does not match scheduled job.")

        scheduled_origin = job.schedule_payload["origin"]
        request_origin = {
            "target_start_index": request.origin.target_start_index,
            "timestamp": request.origin.timestamp,
            "origin_id": request.origin.origin_id,
        }
        if request.task_fingerprint != job.task_fingerprint:
            raise RuntimeError("persisted request task does not match scheduled job.")
        if list(request.series_key) != job.schedule_payload["series_key"]:
            raise RuntimeError("persisted request series_key does not match scheduled job.")
        if request_origin != scheduled_origin:
            raise RuntimeError("persisted request origin does not match scheduled job.")
        return request

    def schedule_job(self, job: ForecastJob) -> RunEvent:
        state = self.load_state(job.run_id)
        if state.status.value != "running":
            raise ValueError("run must be started before scheduling jobs.")
        self.persist_request(job)
        payload = {
            **job.schedule_payload(),
            "request_relative_path": f"requests/{job.job_id}.json",
        }
        return self.append_event(
            job.run_id,
            RunEventType.JOB_SCHEDULED,
            job_id=job.job_id,
            payload=payload,
        )

    def start_job(self, run_id: str, job_id: str) -> RunEvent:
        state = self.load_state(run_id)
        job = state.jobs.get(job_id)
        if job is None:
            raise ValueError(f"job {job_id!r} is not scheduled.")
        return self.append_event(
            run_id,
            RunEventType.JOB_STARTED,
            job_id=job_id,
            payload={"attempt": job.attempts + 1},
        )

    def record_forecast_completed(
        self,
        run_id: str,
        job_id: str,
        *,
        payload: dict[str, Any] | None = None,
    ) -> RunEvent:
        state = self.load_state(run_id)
        job = state.jobs[job_id]
        return self.append_event(
            run_id,
            RunEventType.FORECAST_COMPLETED,
            job_id=job_id,
            payload={"attempt": job.attempts, **(payload or {})},
        )

    def record_job_failed(
        self,
        run_id: str,
        job_id: str,
        *,
        error_type: str,
        message: str,
    ) -> RunEvent:
        state = self.load_state(run_id)
        job = state.jobs[job_id]
        return self.append_event(
            run_id,
            RunEventType.JOB_FAILED,
            job_id=job_id,
            payload={
                "attempt": job.attempts,
                "error_type": error_type,
                "message": message,
            },
        )

    def commit_artifact(
        self,
        run_id: str,
        job_id: str,
        *,
        name: str,
        data: bytes,
    ) -> RunEvent:
        """Durably write an artifact, then record the artifact fact."""

        if not isinstance(data, bytes):
            raise TypeError("artifact data must be bytes.")
        state = self.load_state(run_id)
        job = state.jobs.get(job_id)
        if job is None:
            raise ValueError(f"job {job_id!r} is not scheduled.")
        if job.status is not JobStatus.SUCCEEDED_UNCOMMITTED:
            raise ValueError("artifacts may only be committed after forecast completion.")
        if any(
            record.attempt == job.attempts and record.name == name
            for record in job.artifacts
        ):
            raise ValueError(
                f"artifact {name!r} is already committed for attempt {job.attempts}."
            )

        path = self._artifact_path(
            run_id,
            job_id,
            attempt=job.attempts,
            name=name,
        )
        digest = _sha256(data)
        _atomic_write(path, data)
        relative_path = path.relative_to(self._run_dir(run_id)).as_posix()
        return self.append_event(
            run_id,
            RunEventType.ARTIFACT_COMMITTED,
            job_id=job_id,
            payload={
                "attempt": job.attempts,
                "name": name,
                "relative_path": relative_path,
                "sha256": digest,
                "size_bytes": len(data),
            },
        )

    def read_artifact(
        self,
        run_id: str,
        job_id: str,
        *,
        name: str,
        attempt: int | None = None,
    ) -> bytes:
        state = self.load_state(run_id)
        job = state.jobs.get(job_id)
        if job is None:
            raise ValueError(f"job {job_id!r} is not scheduled.")
        selected_attempt = job.attempts if attempt is None else attempt
        records = [
            record
            for record in job.artifacts
            if record.attempt == selected_attempt and record.name == name
        ]
        if len(records) != 1:
            raise FileNotFoundError(
                f"no unique committed artifact {name!r} for attempt {selected_attempt}."
            )
        record = records[0]
        path = self._run_dir(run_id) / record.relative_path
        data = path.read_bytes()
        if len(data) != record.size_bytes or _sha256(data) != record.sha256:
            raise RuntimeError(f"artifact integrity verification failed for {path}.")
        return data

    def commit_job(self, run_id: str, job_id: str) -> RunEvent:
        state = self.load_state(run_id)
        job = state.jobs[job_id]
        return self.append_event(
            run_id,
            RunEventType.JOB_COMMITTED,
            job_id=job_id,
            payload={"attempt": job.attempts},
        )

    def recover_interrupted_jobs(self, run_id: str) -> tuple[RunEvent, ...]:
        """Convert crash-interrupted nonterminal attempts into explicit failures."""

        state = self.load_state(run_id)
        events: list[RunEvent] = []
        for job_id, job in state.jobs.items():
            if job.status in {JobStatus.RUNNING, JobStatus.SUCCEEDED_UNCOMMITTED}:
                events.append(
                    self.record_job_failed(
                        run_id,
                        job_id,
                        error_type="InterruptedExecution",
                        message="Previous process ended before JobCommitted.",
                    )
                )
        return tuple(events)

    def resumable_job_ids(self, run_id: str) -> tuple[str, ...]:
        return self.load_state(run_id).resumable_job_ids

    def complete_run(self, run_id: str) -> RunEvent:
        return self.append_event(run_id, RunEventType.RUN_COMPLETED)
