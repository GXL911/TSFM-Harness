from __future__ import annotations

import hashlib
import json
import platform
import sys
from dataclasses import dataclass, field
from enum import Enum
from importlib import metadata as importlib_metadata
from threading import Event
from typing import Any

from tsfm_lab.core.result import ForecastResult
from tsfm_lab.runtime.job import ForecastJob


class ProviderKind(str, Enum):
    IN_PROCESS = "in_process"
    PYTHON_SUBPROCESS = "python_subprocess"


class ExecutionError(RuntimeError):
    """Base error for provider/runtime execution failures."""


class ExecutionBackendError(ExecutionError):
    """Backend or adapter execution failed."""


class ExecutionTimeoutError(ExecutionError):
    """Execution exceeded the configured hard timeout."""


class ExecutionCancelledError(ExecutionError):
    """Execution was cancelled by the caller."""


class ExecutionProtocolError(ExecutionError):
    """Provider/worker exchanged malformed or inconsistent data."""


class ExecutionPersistenceError(ExecutionError):
    """Execution failed and the durable failure fact could not be persisted."""


class UnsupportedExecutionPolicyError(ExecutionError):
    """A provider cannot safely enforce the requested execution policy."""


def _canonical_json(raw: dict[str, Any]) -> str:
    try:
        return json.dumps(
            raw,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise TypeError("execution metadata must contain canonical JSON values.") from exc


def _fingerprint(raw: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(raw).encode("utf-8")).hexdigest()


def _harness_version() -> str:
    try:
        return importlib_metadata.version("tsfm-harness")
    except importlib_metadata.PackageNotFoundError:
        return "unknown"


@dataclass(frozen=True)
class ProviderDescriptor:
    """Stable, non-volatile identity of one execution provider configuration."""

    provider_name: str
    provider_kind: ProviderKind
    python_executable: str
    python_version: str
    platform: str
    harness_version: str
    capabilities: tuple[str, ...] = ()
    metadata_json: str = "{}"

    def __post_init__(self) -> None:
        if not isinstance(self.provider_name, str) or not self.provider_name.strip():
            raise ValueError("provider_name must be a non-empty string.")
        object.__setattr__(self, "provider_name", self.provider_name.strip())
        if not isinstance(self.provider_kind, ProviderKind):
            raise TypeError("provider_kind must be a ProviderKind.")
        for label, value in (
            ("python_executable", self.python_executable),
            ("python_version", self.python_version),
            ("platform", self.platform),
            ("harness_version", self.harness_version),
        ):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{label} must be a non-empty string.")
        if not isinstance(self.capabilities, tuple) or not all(
            isinstance(item, str) and item for item in self.capabilities
        ):
            raise TypeError("capabilities must be a tuple of non-empty strings.")
        object.__setattr__(self, "capabilities", tuple(sorted(set(self.capabilities))))

        try:
            metadata = json.loads(self.metadata_json)
        except json.JSONDecodeError as exc:
            raise ValueError("metadata_json must contain valid JSON.") from exc
        if not isinstance(metadata, dict):
            raise TypeError("metadata_json must encode a JSON object.")
        object.__setattr__(self, "metadata_json", _canonical_json(metadata))

    @classmethod
    def current_python(
        cls,
        *,
        provider_name: str,
        provider_kind: ProviderKind,
        python_executable: str | None = None,
        capabilities: tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
    ) -> ProviderDescriptor:
        executable = python_executable or sys.executable
        same_interpreter = executable == sys.executable
        return cls(
            provider_name=provider_name,
            provider_kind=provider_kind,
            python_executable=executable,
            python_version=platform.python_version() if same_interpreter else "unknown",
            platform=platform.platform() if same_interpreter else "unknown",
            harness_version=_harness_version(),
            capabilities=capabilities,
            metadata_json=_canonical_json(metadata or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_name": self.provider_name,
            "provider_kind": self.provider_kind.value,
            "python_executable": self.python_executable,
            "python_version": self.python_version,
            "platform": self.platform,
            "harness_version": self.harness_version,
            "capabilities": list(self.capabilities),
            "metadata": json.loads(self.metadata_json),
        }

    def fingerprint(self) -> str:
        return _fingerprint(self.to_dict())


@dataclass
class CancellationToken:
    """Thread-safe cooperative cancellation token shared with providers."""

    _event: Event = field(default_factory=Event, repr=False)

    def cancel(self) -> None:
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self.is_cancelled:
            raise ExecutionCancelledError("execution was cancelled.")


@dataclass(frozen=True)
class ExecutionContext:
    """Attempt-local execution policy interpreted from an existing ForecastJob."""

    attempt: int
    timeout_seconds: float | None = None
    cancellation_token: CancellationToken = field(
        default_factory=CancellationToken,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        if type(self.attempt) is not int or self.attempt < 1:
            raise ValueError("attempt must be a positive integer.")
        if self.timeout_seconds is not None:
            if type(self.timeout_seconds) not in {int, float}:
                raise TypeError("timeout_seconds must be numeric when provided.")
            timeout = float(self.timeout_seconds)
            if timeout <= 0.0:
                raise ValueError("timeout_seconds must be positive when provided.")
            object.__setattr__(self, "timeout_seconds", timeout)
        if not isinstance(self.cancellation_token, CancellationToken):
            raise TypeError("cancellation_token must be a CancellationToken.")

    @classmethod
    def from_job(
        cls,
        job: ForecastJob,
        *,
        attempt: int,
        cancellation_token: CancellationToken | None = None,
    ) -> ExecutionContext:
        if not isinstance(job, ForecastJob):
            raise TypeError("job must be a ForecastJob.")
        settings = json.loads(job.runtime_policy.settings_json)
        raw_timeout = settings.get("timeout_seconds")
        if raw_timeout is not None and type(raw_timeout) not in {int, float}:
            raise TypeError("runtime_policy.settings.timeout_seconds must be numeric.")
        return cls(
            attempt=attempt,
            timeout_seconds=None if raw_timeout is None else float(raw_timeout),
            cancellation_token=cancellation_token or CancellationToken(),
        )


@dataclass(frozen=True)
class ExecutionResult:
    """Transient successful provider result before durable V0.10 commit."""

    forecast: ForecastResult = field(repr=False)
    provider: ProviderDescriptor
    attempt: int
    started_at_utc: str
    finished_at_utc: str
    elapsed_seconds: float
    metadata_json: str = "{}"

    def __post_init__(self) -> None:
        if not isinstance(self.forecast, ForecastResult):
            raise TypeError("forecast must be a ForecastResult.")
        self.forecast.validate()
        if not isinstance(self.provider, ProviderDescriptor):
            raise TypeError("provider must be a ProviderDescriptor.")
        if type(self.attempt) is not int or self.attempt < 1:
            raise ValueError("attempt must be a positive integer.")
        if not isinstance(self.started_at_utc, str) or not self.started_at_utc:
            raise ValueError("started_at_utc must be a non-empty string.")
        if not isinstance(self.finished_at_utc, str) or not self.finished_at_utc:
            raise ValueError("finished_at_utc must be a non-empty string.")
        elapsed = float(self.elapsed_seconds)
        if elapsed < 0.0:
            raise ValueError("elapsed_seconds must be non-negative.")
        object.__setattr__(self, "elapsed_seconds", elapsed)

        try:
            metadata = json.loads(self.metadata_json)
        except json.JSONDecodeError as exc:
            raise ValueError("metadata_json must contain valid JSON.") from exc
        if not isinstance(metadata, dict):
            raise TypeError("metadata_json must encode a JSON object.")
        object.__setattr__(self, "metadata_json", _canonical_json(metadata))

    @classmethod
    def build(
        cls,
        *,
        forecast: ForecastResult,
        provider: ProviderDescriptor,
        attempt: int,
        started_at_utc: str,
        finished_at_utc: str,
        elapsed_seconds: float,
        metadata: dict[str, Any] | None = None,
    ) -> ExecutionResult:
        return cls(
            forecast=forecast,
            provider=provider,
            attempt=attempt,
            started_at_utc=started_at_utc,
            finished_at_utc=finished_at_utc,
            elapsed_seconds=elapsed_seconds,
            metadata_json=_canonical_json(metadata or {}),
        )

    def event_payload(self) -> dict[str, Any]:
        return {
            "provider": self.provider.to_dict(),
            "provider_fingerprint": self.provider.fingerprint(),
            "started_at_utc": self.started_at_utc,
            "finished_at_utc": self.finished_at_utc,
            "elapsed_seconds": self.elapsed_seconds,
            "execution_metadata": json.loads(self.metadata_json),
        }
