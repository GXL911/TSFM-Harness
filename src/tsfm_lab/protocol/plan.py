from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from tsfm_lab._internal.canonical import canonical_json, fingerprint_json
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.protocol.contracts import (
    ForecastOriginProtocol,
    forecast_protocol_payload,
    require_forecast_origin_protocol,
)
from tsfm_lab.protocol.request import ForecastRequest, build_forecast_request
from tsfm_lab.protocol.window import materialize_window
from tsfm_lab.tasks.spec import ForecastTaskSpec


@dataclass(frozen=True)
class ForecastRequestPlan:
    """Pre-execution canonical request set plus protocol provenance.

    A request plan is deliberately model-independent. It freezes the denominator
    seen by later benchmark layers without requiring those layers to know how a
    protocol or domain compiler produced the requests. Requests may come from
    rolling origins, a market calendar, a business calendar, or another domain
    frontend.

    The container intentionally permits requests with different task fingerprints
    and horizons. Ordinary ``materialize_request_plan`` calls still compile one
    fixed ``ForecastTaskSpec`` at a time, while plan-native benchmark cases may bind
    already-compiled mixed-task request sets produced by domain frontends.
    """

    protocol_payload_json: str
    requests: tuple[ForecastRequest, ...]

    def __post_init__(self) -> None:
        try:
            payload = json.loads(self.protocol_payload_json)
        except json.JSONDecodeError as exc:
            raise ValueError("protocol_payload_json must contain valid JSON.") from exc
        if not isinstance(payload, dict):
            raise TypeError("protocol_payload_json must encode a JSON object.")
        object.__setattr__(
            self,
            "protocol_payload_json",
            canonical_json(
                payload,
                error_message="protocol identity must contain canonical JSON values.",
            ),
        )

        requests = tuple(self.requests)
        if not requests:
            raise ValueError("request plan must contain at least one ForecastRequest.")
        if not all(isinstance(request, ForecastRequest) for request in requests):
            raise TypeError("request plan must contain only ForecastRequest objects.")
        object.__setattr__(self, "requests", requests)

    @classmethod
    def from_requests(
        cls,
        *,
        protocol_payload: dict[str, Any],
        requests: tuple[ForecastRequest, ...],
    ) -> ForecastRequestPlan:
        """Build a request plan from already-compiled canonical requests."""

        return cls(
            protocol_payload_json=canonical_json(
                protocol_payload,
                error_message="protocol identity must contain canonical JSON values.",
            ),
            requests=requests,
        )

    @property
    def protocol_payload(self) -> dict[str, Any]:
        return dict(json.loads(self.protocol_payload_json))

    @property
    def protocol_fingerprint(self) -> str:
        return fingerprint_json(
            self.protocol_payload,
            error_message="protocol identity must contain canonical JSON values.",
        )


def materialize_request_plan(
    dataset: ForecastDataset,
    task: ForecastTaskSpec,
    protocol: ForecastOriginProtocol,
) -> ForecastRequestPlan:
    """Compile one origin protocol into a complete model-legal request set."""

    if not isinstance(dataset, ForecastDataset):
        raise TypeError("dataset must be a ForecastDataset.")
    if not isinstance(task, ForecastTaskSpec):
        raise TypeError("task must be a ForecastTaskSpec.")
    if dataset.spec != task.dataset:
        raise ValueError("dataset.spec must exactly match task.dataset.")
    validated_protocol = require_forecast_origin_protocol(protocol)

    requests: list[ForecastRequest] = []
    for series_key in dataset.series_keys():
        total_length = dataset.series_length(series_key)
        origins = validated_protocol.enumerate_origins(task, total_length=total_length)
        for origin in origins:
            window = materialize_window(dataset, task, origin, series_key=series_key)
            requests.append(build_forecast_request(window, task))

    if not requests:
        raise ValueError("protocol materialized no forecast requests.")

    return ForecastRequestPlan.from_requests(
        protocol_payload=forecast_protocol_payload(validated_protocol),
        requests=tuple(requests),
    )
