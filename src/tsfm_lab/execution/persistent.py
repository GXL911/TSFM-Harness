from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from tsfm_lab.core.forecast_artifact import forecast_result_from_artifact_bytes
from tsfm_lab.execution.contracts import (
    ExecutionBackendError,
    ExecutionCancelledError,
    ExecutionContext,
    ExecutionProtocolError,
    ExecutionResult,
    ExecutionTimeoutError,
    ProviderDescriptor,
    ProviderKind,
)
from tsfm_lab.execution.providers import (
    PythonSubprocessProvider,
    _terminate_process,
    _utc_now,
)
from tsfm_lab.runtime.job import ForecastJob


def _canonical_json(raw: dict[str, Any]) -> str:
    return json.dumps(
        raw,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _read_json_object(path: Path, *, label: str) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExecutionProtocolError(f"{label} is not valid JSON.") from exc
    if not isinstance(raw, dict):
        raise ExecutionProtocolError(f"{label} must be a JSON object.")
    return raw


class PersistentPythonSubprocessProvider(PythonSubprocessProvider):
    """Reuse one isolated Python worker and its adapter session across jobs.

    The worker process is provider-local execution state only. Every ForecastJob
    remains independently scheduled, executed, and committed by V0.10 durable
    truth. Timeout, cancellation, backend failure, or protocol corruption
    invalidates the worker session; the next job lazily starts a fresh process.
    """

    _CAPABILITIES = (
        "hard_timeout",
        "hard_cancellation",
        "process_isolation",
        "persistent_worker_session",
        "persistent_adapter_session",
    )

    def __init__(
        self,
        *,
        python_executable: str | None = None,
        poll_interval_seconds: float = 0.05,
        startup_timeout_seconds: float = 15.0,
    ) -> None:
        super().__init__(
            python_executable=python_executable,
            poll_interval_seconds=poll_interval_seconds,
        )
        startup_timeout = float(startup_timeout_seconds)
        if startup_timeout <= 0.0:
            raise ValueError("startup_timeout_seconds must be positive.")
        self.startup_timeout_seconds = startup_timeout
        self._descriptor = ProviderDescriptor.current_python(
            provider_name="persistent_python_subprocess",
            provider_kind=ProviderKind.PYTHON_SUBPROCESS,
            python_executable=self.python_executable,
            capabilities=self._CAPABILITIES,
        )
        self._temporary_dir = None
        self._root: Path | None = None
        self._process: subprocess.Popen[bytes] | None = None
        self._stdout_handle = None
        self._stderr_handle = None
        self._ready_metadata: dict[str, Any] | None = None

    @property
    def worker_pid(self) -> int | None:
        process = self._process
        if process is None or process.poll() is not None:
            return None
        return process.pid

    def _stderr_tail(self, max_bytes: int = 4000) -> str:
        root = self._root
        if root is None:
            return ""
        path = root / "stderr.log"
        if not path.exists():
            return ""
        data = path.read_bytes()
        return data[-max_bytes:].decode("utf-8", errors="replace").strip()

    def _reset_worker_state(self) -> None:
        process = self._process
        if process is not None and process.stdin is not None:
            try:
                process.stdin.close()
            except OSError:
                pass
        for handle_name in ("_stdout_handle", "_stderr_handle"):
            handle = getattr(self, handle_name)
            if handle is not None:
                try:
                    handle.close()
                except OSError:
                    pass
                setattr(self, handle_name, None)
        if self._temporary_dir is not None:
            try:
                self._temporary_dir.cleanup()
            except OSError:
                pass
        self._temporary_dir = None
        self._root = None
        self._process = None
        self._ready_metadata = None

    def _stop_worker(self, *, graceful: bool) -> None:
        process = self._process
        if process is not None and process.poll() is None:
            if graceful and process.stdin is not None:
                try:
                    process.stdin.write(b'{"op":"shutdown"}\n')
                    process.stdin.flush()
                    process.wait(timeout=2.0)
                except (BrokenPipeError, OSError, subprocess.TimeoutExpired):
                    _terminate_process(process)
            else:
                _terminate_process(process)
        self._reset_worker_state()

    def close(self) -> None:
        self._stop_worker(graceful=True)

    def _start_worker(
        self,
        context: ExecutionContext,
        *,
        job_deadline: float | None,
    ) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        self._reset_worker_state()

        temporary_dir = tempfile.TemporaryDirectory(prefix="tsfm-persistent-exec-")
        root = Path(temporary_dir.name)
        stdout_handle = (root / "stdout.log").open("wb")
        stderr_handle = (root / "stderr.log").open("wb")
        command = [
            self.python_executable,
            "-m",
            "tsfm_lab.execution.worker",
            "--persistent-session-root",
            str(root),
        ]
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=stdout_handle,
            stderr=stderr_handle,
            start_new_session=os.name != "nt",
            creationflags=(
                getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                if os.name == "nt"
                else 0
            ),
        )
        self._temporary_dir = temporary_dir
        self._root = root
        self._stdout_handle = stdout_handle
        self._stderr_handle = stderr_handle
        self._process = process

        ready_path = root / "ready.json"
        startup_deadline = time.monotonic() + self.startup_timeout_seconds
        while not ready_path.exists():
            if context.cancellation_token.is_cancelled:
                self._stop_worker(graceful=False)
                raise ExecutionCancelledError(
                    "persistent subprocess worker startup was cancelled."
                )
            now = time.monotonic()
            if job_deadline is not None and now >= job_deadline:
                self._stop_worker(graceful=False)
                raise ExecutionTimeoutError(
                    f"persistent subprocess execution exceeded timeout={context.timeout_seconds}s."
                )
            if now >= startup_deadline:
                tail = self._stderr_tail()
                self._stop_worker(graceful=False)
                raise ExecutionBackendError(
                    "persistent subprocess worker did not become ready within "
                    f"{self.startup_timeout_seconds}s: {tail}"
                )
            if process.poll() is not None:
                tail = self._stderr_tail()
                returncode = process.returncode
                self._reset_worker_state()
                raise ExecutionBackendError(
                    f"persistent subprocess worker exited during startup with code "
                    f"{returncode}: {tail}"
                )
            time.sleep(self.poll_interval_seconds)

        ready = _read_json_object(ready_path, label="persistent worker ready metadata")
        if ready.get("pid") != process.pid:
            self._stop_worker(graceful=False)
            raise ExecutionProtocolError("persistent worker ready PID mismatch.")
        session_id = ready.get("adapter_session_id")
        if not isinstance(session_id, str) or not session_id:
            self._stop_worker(graceful=False)
            raise ExecutionProtocolError(
                "persistent worker ready metadata requires adapter_session_id."
            )
        self._ready_metadata = ready

    def _send_execute_command(
        self,
        *,
        command_id: str,
        input_name: str,
        forecast_name: str,
        metadata_name: str,
        status_name: str,
    ) -> None:
        process = self._process
        if process is None or process.poll() is not None or process.stdin is None:
            raise ExecutionProtocolError("persistent worker is not available.")
        command = {
            "op": "execute",
            "command_id": command_id,
            "input_name": input_name,
            "forecast_name": forecast_name,
            "metadata_name": metadata_name,
            "status_name": status_name,
        }
        try:
            process.stdin.write((_canonical_json(command) + "\n").encode("utf-8"))
            process.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            tail = self._stderr_tail()
            self._stop_worker(graceful=False)
            raise ExecutionBackendError(
                f"persistent worker command channel failed: {tail}"
            ) from exc

    def _actual_descriptor(self, child_metadata: dict[str, object]) -> ProviderDescriptor:
        required = (
            "python_executable",
            "python_version",
            "platform",
            "harness_version",
        )
        values: dict[str, str] = {}
        for field_name in required:
            value = child_metadata.get(field_name)
            if not isinstance(value, str) or not value:
                raise ExecutionProtocolError(
                    f"persistent subprocess metadata requires non-empty {field_name}."
                )
            values[field_name] = value
        return ProviderDescriptor(
            provider_name="persistent_python_subprocess",
            provider_kind=ProviderKind.PYTHON_SUBPROCESS,
            python_executable=values["python_executable"],
            python_version=values["python_version"],
            platform=values["platform"],
            harness_version=values["harness_version"],
            capabilities=self._CAPABILITIES,
            metadata_json=_canonical_json(
                {"configured_python_executable": self.python_executable}
            ),
        )

    def execute(self, job: ForecastJob, context: ExecutionContext) -> ExecutionResult:
        if not isinstance(job, ForecastJob):
            raise TypeError("job must be a ForecastJob.")
        if not isinstance(context, ExecutionContext):
            raise TypeError("context must be an ExecutionContext.")
        context.cancellation_token.raise_if_cancelled()

        started_at = _utc_now()
        started_monotonic = time.monotonic()
        deadline = (
            None
            if context.timeout_seconds is None
            else started_monotonic + context.timeout_seconds
        )
        self._start_worker(context, job_deadline=deadline)
        process = self._process
        root = self._root
        ready = self._ready_metadata
        if process is None or root is None or ready is None:
            raise ExecutionProtocolError("persistent worker state is incomplete after startup.")
        if context.cancellation_token.is_cancelled:
            self._stop_worker(graceful=False)
            raise ExecutionCancelledError("persistent subprocess execution was cancelled.")
        if deadline is not None and time.monotonic() >= deadline:
            self._stop_worker(graceful=False)
            raise ExecutionTimeoutError(
                f"persistent subprocess execution exceeded timeout={context.timeout_seconds}s."
            )

        command_id = uuid.uuid4().hex
        input_name = f"{command_id}.input.json"
        forecast_name = f"{command_id}.forecast.json"
        metadata_name = f"{command_id}.metadata.json"
        status_name = f"{command_id}.status.json"
        input_path = root / input_name
        forecast_path = root / forecast_name
        metadata_path = root / metadata_name
        status_path = root / status_name
        input_path.write_text(_canonical_json(self._execution_envelope(job)), encoding="utf-8")
        self._send_execute_command(
            command_id=command_id,
            input_name=input_name,
            forecast_name=forecast_name,
            metadata_name=metadata_name,
            status_name=status_name,
        )

        while not status_path.exists():
            if context.cancellation_token.is_cancelled:
                self._stop_worker(graceful=False)
                raise ExecutionCancelledError(
                    "persistent subprocess execution was cancelled."
                )
            if deadline is not None and time.monotonic() >= deadline:
                self._stop_worker(graceful=False)
                raise ExecutionTimeoutError(
                    f"persistent subprocess execution exceeded timeout={context.timeout_seconds}s."
                )
            if process.poll() is not None:
                tail = self._stderr_tail()
                returncode = process.returncode
                self._reset_worker_state()
                raise ExecutionBackendError(
                    f"persistent subprocess worker exited with code {returncode}: {tail}"
                )
            time.sleep(self.poll_interval_seconds)

        if deadline is not None and time.monotonic() >= deadline:
            self._stop_worker(graceful=False)
            raise ExecutionTimeoutError(
                f"persistent subprocess execution exceeded timeout={context.timeout_seconds}s."
            )

        status = _read_json_object(status_path, label="persistent worker status")
        if status.get("command_id") != command_id:
            self._stop_worker(graceful=False)
            raise ExecutionProtocolError("persistent worker command_id mismatch.")
        if status.get("status") == "error":
            error_type = str(status.get("error_type", "ExecutionBackendError"))
            message = str(status.get("message", "persistent worker execution failed"))
            tail = self._stderr_tail()
            self._stop_worker(graceful=False)
            suffix = f"; worker stderr: {tail}" if tail else ""
            raise ExecutionBackendError(f"{error_type}: {message}{suffix}")
        if status.get("status") != "ok":
            self._stop_worker(graceful=False)
            raise ExecutionProtocolError("persistent worker returned unknown status.")

        try:
            forecast = forecast_result_from_artifact_bytes(forecast_path.read_bytes())
            child_metadata = _read_json_object(
                metadata_path,
                label="persistent worker execution metadata",
            )
            for field_name, expected in (
                ("job_id", job.job_id),
                ("request_fingerprint", job.request_fingerprint),
                ("model_route_fingerprint", job.model_route.fingerprint()),
                ("runtime_policy_fingerprint", job.runtime_policy.fingerprint()),
            ):
                if child_metadata.get(field_name) != expected:
                    raise ExecutionProtocolError(
                        f"persistent worker metadata mismatch for {field_name}."
                    )
            if child_metadata.get("pid") != process.pid:
                raise ExecutionProtocolError("persistent worker execution PID mismatch.")
            adapter_session = child_metadata.get("adapter_session")
            if not isinstance(adapter_session, dict):
                raise ExecutionProtocolError(
                    "persistent worker metadata requires adapter_session."
                )
            if adapter_session.get("session_id") != ready.get("adapter_session_id"):
                raise ExecutionProtocolError(
                    "persistent worker adapter session identity changed unexpectedly."
                )
            actual_descriptor = self._actual_descriptor(child_metadata)
        except (OSError, TypeError, ValueError, ExecutionProtocolError) as exc:
            self._stop_worker(graceful=False)
            if isinstance(exc, ExecutionProtocolError):
                raise
            raise ExecutionProtocolError(
                "persistent worker returned invalid output artifacts."
            ) from exc
        finally:
            for path in (input_path, forecast_path, metadata_path, status_path):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass

        elapsed = time.monotonic() - started_monotonic
        return ExecutionResult.build(
            forecast=forecast,
            provider=actual_descriptor,
            attempt=context.attempt,
            started_at_utc=started_at,
            finished_at_utc=_utc_now(),
            elapsed_seconds=elapsed,
            metadata={
                "child": child_metadata,
                "worker_session": {
                    "pid": process.pid,
                    "adapter_session_id": ready["adapter_session_id"],
                    "cache_hit": bool(adapter_session.get("cache_hit")),
                },
            },
        )
