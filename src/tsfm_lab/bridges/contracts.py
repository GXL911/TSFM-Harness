from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from tsfm_lab._internal.canonical import canonical_json, fingerprint_json
from tsfm_lab.benchmark.control import BenchmarkCaseSpec


class BridgeCompatibilityError(ValueError):
    """Raised when external semantics cannot be represented exactly."""


@dataclass(frozen=True)
class BridgeProvenance:
    """Noncanonical provenance for one external-definition translation."""

    source: str
    external_id: str
    source_payload_json: str
    source_version: str | None = None
    bridge_schema_version: int = 1

    def __post_init__(self) -> None:
        if self.bridge_schema_version != 1:
            raise ValueError("bridge_schema_version must be 1.")
        for label in ("source", "external_id"):
            value = getattr(self, label)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, value.strip())
        if self.source_version is not None:
            if not isinstance(self.source_version, str) or not self.source_version.strip():
                raise ValueError("source_version must be None or a non-empty string.")
            object.__setattr__(self, "source_version", self.source_version.strip())
        try:
            payload = json.loads(self.source_payload_json)
        except json.JSONDecodeError as exc:
            raise ValueError("source_payload_json must contain valid JSON.") from exc
        if not isinstance(payload, dict):
            raise TypeError("source_payload_json must encode a JSON object.")
        object.__setattr__(
            self,
            "source_payload_json",
            canonical_json(
                payload,
                error_message="bridge provenance payload must contain canonical JSON values.",
            ),
        )

    @classmethod
    def from_payload(
        cls,
        *,
        source: str,
        external_id: str,
        payload: dict[str, Any],
        source_version: str | None = None,
    ) -> BridgeProvenance:
        return cls(
            source=source,
            external_id=external_id,
            source_version=source_version,
            source_payload_json=canonical_json(
                payload,
                error_message="bridge provenance payload must contain canonical JSON values.",
            ),
        )

    @property
    def source_payload(self) -> dict[str, Any]:
        return dict(json.loads(self.source_payload_json))

    def identity_payload(self) -> dict[str, Any]:
        return {
            "bridge_schema_version": self.bridge_schema_version,
            "source": self.source,
            "source_version": self.source_version,
            "external_id": self.external_id,
            "source_payload": self.source_payload,
        }

    def fingerprint(self) -> str:
        return fingerprint_json(self.identity_payload())


@dataclass(frozen=True)
class BridgedBenchmarkCase:
    """Canonical internal benchmark case plus noncanonical external provenance."""

    case: BenchmarkCaseSpec
    provenance: BridgeProvenance

    def __post_init__(self) -> None:
        if not isinstance(self.case, BenchmarkCaseSpec):
            raise TypeError("case must be a BenchmarkCaseSpec.")
        if not isinstance(self.provenance, BridgeProvenance):
            raise TypeError("provenance must be a BridgeProvenance.")

    def translation_fingerprint(self) -> str:
        """Identify this translation artifact without replacing benchmark identity."""

        return fingerprint_json(
            {
                "case_fingerprint": self.case.fingerprint(),
                "provenance_fingerprint": self.provenance.fingerprint(),
            }
        )
