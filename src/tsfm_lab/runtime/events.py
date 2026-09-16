from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

RUN_EVENT_SCHEMA_VERSION = 1


class RunEventType(str, Enum):
    RUN_STARTED = "run_started"
    JOB_SCHEDULED = "job_scheduled"
    JOB_STARTED = "job_started"
    FORECAST_COMPLETED = "forecast_completed"
    ARTIFACT_COMMITTED = "artifact_committed"
    JOB_FAILED = "job_failed"
    JOB_COMMITTED = "job_committed"
    RUN_COMPLETED = "run_completed"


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
        raise TypeError("event payload must contain canonical JSON values.") from exc


def _normalize_utc_timestamp(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("occurred_at_utc must be ISO-8601.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("occurred_at_utc must include a timezone offset.")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class RunEvent:
    """Immutable durable fact in one run event stream."""

    sequence: int
    run_id: str
    event_type: RunEventType
    occurred_at_utc: str
    payload: dict[str, Any]
    job_id: str | None = None
    event_id: str = ""
    schema_version: int = RUN_EVENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RUN_EVENT_SCHEMA_VERSION:
            raise ValueError(f"schema_version must be {RUN_EVENT_SCHEMA_VERSION}.")
        if type(self.sequence) is not int or self.sequence < 1:
            raise ValueError("sequence must be a positive integer.")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise ValueError("run_id must be a non-empty string.")
        object.__setattr__(self, "run_id", self.run_id.strip())
        object.__setattr__(self, "event_type", RunEventType(self.event_type))
        object.__setattr__(self, "occurred_at_utc", _normalize_utc_timestamp(self.occurred_at_utc))

        if self.job_id is not None:
            if not isinstance(self.job_id, str) or not self.job_id.strip():
                raise ValueError("job_id must be None or a non-empty string.")
            object.__setattr__(self, "job_id", self.job_id.strip())
        if not isinstance(self.payload, dict):
            raise TypeError("payload must be a dict.")
        canonical_payload = json.loads(_canonical_json(self.payload))
        object.__setattr__(self, "payload", canonical_payload)

        expected_id = self.compute_event_id()
        if self.event_id:
            if self.event_id != expected_id:
                raise ValueError("event_id does not match canonical event contents.")
        else:
            object.__setattr__(self, "event_id", expected_id)

    @classmethod
    def create(
        cls,
        *,
        sequence: int,
        run_id: str,
        event_type: RunEventType,
        payload: dict[str, Any] | None = None,
        job_id: str | None = None,
        occurred_at_utc: str | None = None,
    ) -> RunEvent:
        timestamp = occurred_at_utc or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        return cls(
            sequence=sequence,
            run_id=run_id,
            event_type=event_type,
            occurred_at_utc=timestamp,
            payload=payload or {},
            job_id=job_id,
        )

    def identity_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "sequence": self.sequence,
            "run_id": self.run_id,
            "job_id": self.job_id,
            "event_type": self.event_type.value,
            "occurred_at_utc": self.occurred_at_utc,
            "payload": self.payload,
        }

    def compute_event_id(self) -> str:
        return hashlib.sha256(_canonical_json(self.identity_payload()).encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {**self.identity_payload(), "event_id": self.event_id}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> RunEvent:
        if not isinstance(raw, dict):
            raise TypeError("event must be a dict.")
        return cls(
            schema_version=int(raw["schema_version"]),
            sequence=int(raw["sequence"]),
            run_id=str(raw["run_id"]),
            job_id=raw.get("job_id"),
            event_type=RunEventType(raw["event_type"]),
            occurred_at_utc=str(raw["occurred_at_utc"]),
            payload=dict(raw["payload"]),
            event_id=str(raw["event_id"]),
        )
