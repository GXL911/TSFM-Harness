from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path

from tsfm_lab.core.forecast_artifact import forecast_result_from_artifact_bytes
from tsfm_lab.execution.adapter import ForecastAdapterSession
from tsfm_lab.execution.contracts import (
    ExecutionBackendError,
    ExecutionCancelledError,
    ExecutionContext,
    ExecutionProtocolError,
    ExecutionResult,
    ExecutionTimeoutError,
    ProviderDescriptor,
    ProviderKind,
    UnsupportedExecutionPolicyError,
)
from tsfm_lab.runtime.codec import forecast_request_to_dict
from tsfm_lab.runtime.job import ForecastJob


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ExecutionProvider(ABC):
    """Provider interface for executing one already-defined ForecastJob."""

    @property
    @abstractmethod
    def descriptor(self) -> ProviderDescriptor:
        pass

    @abstractmethod
    def execute(self, job: ForecastJob, context: ExecutionContext) -> ExecutionResult:
        pass

    def close(self) -> None:
        """Release provider-owned execution resources, if any."""

    def __enter__(self) -> ExecutionProvider:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()


class InProcessProvider(ExecutionProvider):
    """Execute adapters in-process while reusing one provider-owned adapter session."""

    _CAPABILITIES = ("cooperative_cancellation", "persistent_adapter_session")

    def __init__(self, *, adapter_session: ForecastAdapterSession | None = None) -> None:
        self._adapter_session = adapter_session or ForecastAdapterSession()
        self._descriptor = ProviderDescriptor.current_python(
            provider_name="in_process",
            provider_kind=ProviderKind.IN_PROCESS,
            capabilities=self._CAPABILITIES,
        )

    @property
    def descriptor(self) -> ProviderDescriptor:
        return self._descriptor

    @property
    def adapter_session_id(self) -> str:
        return self._adapter_session.session_id

    def close(self) -> None:
        self._adapter_session.close()

    def execute(self, job: ForecastJob, context: ExecutionContext) -> ExecutionResult:
        if not isinstance(job, ForecastJob):
            raise TypeError("job must be a ForecastJob.")
        if not isinstance(context, ExecutionContext):
            raise TypeError("context must be an ExecutionContext.")
        job.validate_request_identity()
        if context.timeout_seconds is not None:
            raise UnsupportedExecutionPolicyError(
                "InProcessProvider cannot safely enforce hard timeout; "
                "use PythonSubprocessProvider."
            )

        context.cancellation_token.raise_if_cancelled()
        started_at = _utc_now()
        started = time.monotonic()
        try:
            session_execution = self._adapter_session.execute(job.request, job.model_route)
            forecast = session_execution.forecast
        except ExecutionCancelledError:
            raise
        except Exception as exc:
            raise ExecutionBackendError(
                f"in-process backend failed with {type(exc).__name__}: {exc}"
            ) from exc
        elapsed = time.monotonic() - started
        context.cancellation_token.raise_if_cancelled()
        return ExecutionResult.build(
            forecast=forecast,
            provider=self.descriptor,
            attempt=context.attempt,
            started_at_utc=started_at,
            finished_at_utc=_utc_now(),
            elapsed_seconds=elapsed,
            metadata={
                "pid": os.getpid(),
                "adapter_session": {
                    "session_id": session_execution.session_id,
                    "model_route_fingerprint": session_execution.model_route_fingerprint,
                    "cache_hit": session_execution.cache_hit,
                },
            },
        )


def _terminate_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if os.name != "nt":
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    else:
        process.terminate()
    try:
        process.wait(timeout=1.0)
        return
    except subprocess.TimeoutExpired:
        pass

    if os.name != "nt":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return
    else:
        process.kill()
    try:
        process.wait(timeout=1.0)
    except subprocess.TimeoutExpired:
        return


class PythonSubprocessProvider(ExecutionProvider):
    """Execute one ForecastJob in a separate Python worker process."""

    _CAPABILITIES = ("hard_timeout", "hard_cancellation", "process_isolation")

    def __init__(
        self,
        *,
        python_executable: str | None = None,
        poll_interval_seconds: float = 0.05,
    ) -> None:
        executable = python_executable or sys.executable
        if not isinstance(executable, str) or not executable:
            raise ValueError("python_executable must be a non-empty string.")
        poll_interval = float(poll_interval_seconds)
        if poll_interval <= 0.0:
            raise ValueError("poll_interval_seconds must be positive.")
        self.python_executable = executable
        self.poll_interval_seconds = poll_interval
        self._descriptor = ProviderDescriptor.current_python(
            provider_name="python_subprocess",
            provider_kind=ProviderKind.PYTHON_SUBPROCESS,
            python_executable=executable,
            capabilities=self._CAPABILITIES,
        )

    @property
    def descriptor(self) -> ProviderDescriptor:
        return self._descriptor

    def _execution_envelope(self, job: ForecastJob) -> dict[str, object]:
        return {
            "schema_version": 1,
            "job_id": job.job_id,
            "request_fingerprint": job.request_fingerprint,
            "model_route_fingerprint": job.model_route.fingerprint(),
            "runtime_policy_fingerprint": job.runtime_policy.fingerprint(),
            "request": forecast_request_to_dict(job.request),
            "model_route": job.model_route.to_dict(),
            "runtime_policy": job.runtime_policy.to_dict(),
        }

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
                    f"subprocess worker metadata requires non-empty {field_name}."
                )
            values[field_name] = value
        return ProviderDescriptor(
            provider_name="python_subprocess",
            provider_kind=ProviderKind.PYTHON_SUBPROCESS,
            python_executable=values["python_executable"],
            python_version=values["python_version"],
            platform=values["platform"],
            harness_version=values["harness_version"],
            capabilities=self._CAPABILITIES,
            metadata_json=json.dumps(
                {"configured_python_executable": self.python_executable},
                sort_keys=True,
                separators=(",", ":"),
            ),
        )

    def execute(self, job: ForecastJob, context: ExecutionContext) -> ExecutionResult:
        if not isinstance(job, ForecastJob):
            raise TypeError("job must be a ForecastJob.")
        if not isinstance(context, ExecutionContext):
            raise TypeError("context must be an ExecutionContext.")
        job.validate_request_identity()
        context.cancellation_token.raise_if_cancelled()

        started_at = _utc_now()
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="tsfm-exec-") as temporary_dir:
            root = Path(temporary_dir)
            input_path = root / "input.json"
            forecast_path = root / "forecast.json"
            metadata_path = root / "metadata.json"
            input_path.write_text(
                json.dumps(
                    self._execution_envelope(job),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=True,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            command = [
                self.python_executable,
                "-m",
                "tsfm_lab.execution.worker",
                "--input",
                str(input_path),
                "--forecast-output",
                str(forecast_path),
                "--metadata-output",
                str(metadata_path),
            ]
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=os.name != "nt",
                creationflags=(
                    getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                    if os.name == "nt"
                    else 0
                ),
            )
            deadline = (
                None
                if context.timeout_seconds is None
                else started + context.timeout_seconds
            )
            stdout = b""
            stderr = b""
            try:
                while True:
                    if context.cancellation_token.is_cancelled:
                        _terminate_process(process)
                        raise ExecutionCancelledError("subprocess execution was cancelled.")
                    if deadline is not None and time.monotonic() >= deadline:
                        _terminate_process(process)
                        raise ExecutionTimeoutError(
                            f"subprocess execution exceeded timeout={context.timeout_seconds}s."
                        )
                    try:
                        stdout, stderr = process.communicate(
                            timeout=self.poll_interval_seconds
                        )
                        break
                    except subprocess.TimeoutExpired:
                        continue
            except (ExecutionCancelledError, ExecutionTimeoutError):
                raise
            except Exception:
                _terminate_process(process)
                raise

            if process.returncode != 0:
                message = stderr.decode("utf-8", errors="replace").strip()
                if len(message) > 4000:
                    message = message[-4000:]
                raise ExecutionBackendError(
                    f"subprocess backend exited with code {process.returncode}: {message}"
                )
            if not forecast_path.exists() or not metadata_path.exists():
                raise ExecutionProtocolError(
                    "subprocess worker succeeded without required output artifacts."
                )

            forecast_bytes = forecast_path.read_bytes()
            try:
                forecast = forecast_result_from_artifact_bytes(forecast_bytes)
            except (TypeError, ValueError) as exc:
                raise ExecutionProtocolError(
                    "subprocess worker returned an invalid forecast artifact."
                ) from exc
            try:
                child_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ExecutionProtocolError(
                    "subprocess worker returned invalid execution metadata."
                ) from exc
            if not isinstance(child_metadata, dict):
                raise ExecutionProtocolError(
                    "subprocess worker metadata must be a JSON object."
                )
            for field_name, expected in (
                ("job_id", job.job_id),
                ("request_fingerprint", job.request_fingerprint),
                ("model_route_fingerprint", job.model_route.fingerprint()),
                ("runtime_policy_fingerprint", job.runtime_policy.fingerprint()),
            ):
                if child_metadata.get(field_name) != expected:
                    raise ExecutionProtocolError(
                        f"subprocess worker metadata mismatch for {field_name}."
                    )
            actual_descriptor = self._actual_descriptor(child_metadata)

        elapsed = time.monotonic() - started
        return ExecutionResult.build(
            forecast=forecast,
            provider=actual_descriptor,
            attempt=context.attempt,
            started_at_utc=started_at,
            finished_at_utc=_utc_now(),
            elapsed_seconds=elapsed,
            metadata={
                "child": child_metadata,
                "returncode": process.returncode,
                "stdout_sha256": _sha256(stdout),
                "stderr_sha256": _sha256(stderr),
                "stdout_size_bytes": len(stdout),
                "stderr_size_bytes": len(stderr),
            },
        )
