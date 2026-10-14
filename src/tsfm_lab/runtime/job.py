from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from tsfm_lab._internal.canonical import canonical_json, fingerprint_json
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.codec import forecast_request_fingerprint

_JOB_IDENTITY_FIELDS = (
    "task_fingerprint",
    "request_fingerprint",
    "series_key",
    "origin",
    "model_route_fingerprint",
    "runtime_policy_fingerprint",
)


def _canonical_config(raw: dict[str, Any]) -> str:
    return canonical_json(
        raw,
        error_message="runtime configuration must contain canonical JSON values.",
    )


def _fingerprint(raw: dict[str, Any]) -> str:
    return fingerprint_json(
        raw,
        error_message="runtime configuration must contain canonical JSON values.",
    )


def semantic_job_id_from_schedule_payload(payload: dict[str, Any]) -> str:
    """Recompute the run-independent job id from durable scheduling semantics."""

    if not isinstance(payload, dict):
        raise TypeError("schedule payload must be a dict.")
    missing = [field for field in _JOB_IDENTITY_FIELDS if field not in payload]
    if missing:
        raise ValueError(f"schedule payload is missing identity fields: {missing}.")
    identity_payload = {field: payload[field] for field in _JOB_IDENTITY_FIELDS}
    return _fingerprint(identity_payload)


def validate_scheduled_job_identity(job_id: str, payload: dict[str, Any]) -> None:
    """Validate redundant schedule metadata against one canonical semantic identity."""

    if not isinstance(job_id, str) or not job_id:
        raise ValueError("job_id must be a non-empty string.")
    expected_job_id = semantic_job_id_from_schedule_payload(payload)
    if job_id != expected_job_id:
        raise ValueError("job_scheduled job_id does not match semantic identity payload.")

    for config_field, fingerprint_field in (
        ("model_route", "model_route_fingerprint"),
        ("runtime_policy", "runtime_policy_fingerprint"),
    ):
        raw_config = payload.get(config_field)
        if not isinstance(raw_config, dict):
            raise ValueError(f"job_scheduled payload requires object field {config_field!r}.")
        if _fingerprint(raw_config) != payload[fingerprint_field]:
            raise ValueError(
                f"job_scheduled {config_field} does not match {fingerprint_field}."
            )

    request_relative_path = payload.get("request_relative_path")
    expected_request_path = f"requests/{job_id}.json"
    if request_relative_path != expected_request_path:
        raise ValueError(
            "job_scheduled request_relative_path does not match canonical job request path."
        )


@dataclass(frozen=True)
class ModelRoute:
    """Immutable identity of the model/adapter route used by one job."""

    model_name: str
    model_id: str | None = None
    adapter_kwargs_json: str = "{}"

    def __post_init__(self) -> None:
        if not isinstance(self.model_name, str) or not self.model_name.strip():
            raise ValueError("model_name must be a non-empty string.")
        object.__setattr__(self, "model_name", self.model_name.strip())

        if self.model_id is not None:
            if not isinstance(self.model_id, str) or not self.model_id.strip():
                raise ValueError("model_id must be None or a non-empty string.")
            object.__setattr__(self, "model_id", self.model_id.strip())

        try:
            kwargs = json.loads(self.adapter_kwargs_json)
        except json.JSONDecodeError as exc:
            raise ValueError("adapter_kwargs_json must contain valid JSON.") from exc
        if not isinstance(kwargs, dict):
            raise TypeError("adapter_kwargs_json must encode a JSON object.")
        object.__setattr__(self, "adapter_kwargs_json", _canonical_config(kwargs))

    @classmethod
    def from_dict(
        cls,
        model_name: str,
        *,
        model_id: str | None = None,
        adapter_kwargs: dict[str, Any] | None = None,
    ) -> ModelRoute:
        return cls(
            model_name=model_name,
            model_id=model_id,
            adapter_kwargs_json=_canonical_config(adapter_kwargs or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_name": self.model_name,
            "model_id": self.model_id,
            "adapter_kwargs": json.loads(self.adapter_kwargs_json),
        }

    def fingerprint(self) -> str:
        return _fingerprint(self.to_dict())


@dataclass(frozen=True)
class RuntimePolicy:
    """Immutable identity for execution policy without owning executor behavior yet.

    V0.10 records policy identity only. V0.12 may define and interpret concrete
    executor/resource/timeout fields while retaining this fingerprint boundary.
    """

    policy_name: str = "default"
    settings_json: str = "{}"

    def __post_init__(self) -> None:
        if not isinstance(self.policy_name, str) or not self.policy_name.strip():
            raise ValueError("policy_name must be a non-empty string.")
        object.__setattr__(self, "policy_name", self.policy_name.strip())

        try:
            settings = json.loads(self.settings_json)
        except json.JSONDecodeError as exc:
            raise ValueError("settings_json must contain valid JSON.") from exc
        if not isinstance(settings, dict):
            raise TypeError("settings_json must encode a JSON object.")
        object.__setattr__(self, "settings_json", _canonical_config(settings))

    @classmethod
    def from_dict(
        cls,
        policy_name: str = "default",
        *,
        settings: dict[str, Any] | None = None,
    ) -> RuntimePolicy:
        return cls(policy_name=policy_name, settings_json=_canonical_config(settings or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_name": self.policy_name,
            "settings": json.loads(self.settings_json),
        }

    def fingerprint(self) -> str:
        return _fingerprint(self.to_dict())


@dataclass(frozen=True)
class ForecastJob:
    """One run-bound execution unit with deterministic semantic identity."""

    run_id: str
    request: ForecastRequest = field(repr=False, compare=False)
    model_route: ModelRoute
    runtime_policy: RuntimePolicy = field(default_factory=RuntimePolicy)
    request_fingerprint: str = field(init=False)
    job_id: str = field(init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise ValueError("run_id must be a non-empty string.")
        object.__setattr__(self, "run_id", self.run_id.strip())
        if not isinstance(self.request, ForecastRequest):
            raise TypeError("request must be a ForecastRequest.")
        if not isinstance(self.model_route, ModelRoute):
            raise TypeError("model_route must be a ModelRoute.")
        if not isinstance(self.runtime_policy, RuntimePolicy):
            raise TypeError("runtime_policy must be a RuntimePolicy.")

        object.__setattr__(self, "request", deepcopy(self.request))
        request_fingerprint = forecast_request_fingerprint(self.request)
        object.__setattr__(self, "request_fingerprint", request_fingerprint)
        object.__setattr__(
            self,
            "job_id",
            semantic_job_id_from_schedule_payload(self.identity_payload()),
        )

    def validate_request_identity(self) -> None:
        """Detect mutation of this job's owned request before execution/commit."""

        self.request.__post_init__()
        if forecast_request_fingerprint(self.request) != self.request_fingerprint:
            raise RuntimeError("ForecastJob request was mutated after identity binding.")

    def identity_payload(self) -> dict[str, Any]:
        """Return run-independent semantic job identity."""

        return {
            "task_fingerprint": self.request.task_fingerprint,
            "request_fingerprint": getattr(
                self,
                "request_fingerprint",
                forecast_request_fingerprint(self.request),
            ),
            "series_key": list(self.request.series_key),
            "origin": {
                "target_start_index": self.request.origin.target_start_index,
                "timestamp": self.request.origin.timestamp,
                "origin_id": self.request.origin.origin_id,
            },
            "model_route_fingerprint": self.model_route.fingerprint(),
            "runtime_policy_fingerprint": self.runtime_policy.fingerprint(),
        }

    def schedule_payload(self) -> dict[str, Any]:
        """Return durable metadata required to project scheduled job state."""

        return {
            **self.identity_payload(),
            "model_route": self.model_route.to_dict(),
            "runtime_policy": self.runtime_policy.to_dict(),
        }
