from __future__ import annotations

import json
from typing import Any, Protocol, runtime_checkable

from tsfm_lab._internal.canonical import canonical_json, fingerprint_json
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


@runtime_checkable
class ForecastOriginProtocol(Protocol):
    """Structural contract for protocols that enumerate forecast origins.

    The generic forecasting core only requires two things from an origin
    protocol: deterministic semantic identity and deterministic origin
    enumeration for one fixed task/series. Domain-specific calendar logic may
    live behind this seam as long as it compiles to canonical ``ForecastOrigin``
    values without making the generic protocol layer import that domain.
    """

    def identity_payload(self) -> dict[str, Any]:
        """Return canonical-JSON-compatible protocol semantics."""

    def enumerate_origins(
        self,
        task: ForecastTaskSpec,
        *,
        total_length: int,
    ) -> tuple[ForecastOrigin, ...]:
        """Enumerate validated origins in deterministic order."""


def require_forecast_origin_protocol(protocol: object) -> ForecastOriginProtocol:
    """Validate the structural origin-protocol boundary and its identity payload."""

    if not isinstance(protocol, ForecastOriginProtocol):
        raise TypeError(
            "protocol must implement identity_payload() and enumerate_origins()."
        )
    payload = protocol.identity_payload()
    if not isinstance(payload, dict):
        raise TypeError("protocol.identity_payload() must return a dict.")
    canonical_json(
        payload,
        error_message="protocol identity must contain canonical JSON values.",
    )
    return protocol


def forecast_protocol_payload(protocol: object) -> dict[str, Any]:
    """Return a normalized copy of one protocol's semantic identity payload."""

    validated = require_forecast_origin_protocol(protocol)
    return json.loads(
        canonical_json(
            validated.identity_payload(),
            error_message="protocol identity must contain canonical JSON values.",
        )
    )


def forecast_protocol_fingerprint(protocol: object) -> str:
    """Fingerprint protocol semantics without coupling to a concrete protocol class."""

    return fingerprint_json(
        forecast_protocol_payload(protocol),
        error_message="protocol identity must contain canonical JSON values.",
    )
