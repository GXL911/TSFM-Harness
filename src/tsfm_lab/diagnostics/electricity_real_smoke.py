"""Evidence contracts for the DE-LU A6 real-data smoke station.

The smoke runner lives above the domain/runtime/evaluation layers. This module
keeps only the small deterministic case matrix and the machine-readable evidence
schema so CI can validate captured smoke evidence without requiring local raw
SMARD exports.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tsfm_lab._internal.canonical import fingerprint_json, validate_sha256_hex
from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    ElectricityMarketScope,
    delivery_day_calendar,
    market_regime_for_delivery_day,
)

_REAL_SMOKE_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class ElectricityRealSmokeCase:
    """One real-data market-day smoke case with explicit baseline geometry."""

    case_id: str
    delivery_day: str
    regime_id: str
    partition_id: str
    context_length: int
    seasonal_period: int
    expected_horizon: int

    def __post_init__(self) -> None:
        for label in ("case_id", "delivery_day", "regime_id", "partition_id"):
            value = getattr(self, label)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, value.strip())
        for label in ("context_length", "seasonal_period", "expected_horizon"):
            value = getattr(self, label)
            if type(value) is not int or value < 1:
                raise ValueError(f"{label} must be a positive integer.")
        if self.context_length <= self.seasonal_period:
            raise ValueError("context_length must exceed seasonal_period.")

    def validate_against_scope(
        self,
        scope: ElectricityMarketScope = DE_LU_DAY_AHEAD_SCOPE,
    ) -> None:
        regime = market_regime_for_delivery_day(scope, self.delivery_day)
        if regime.regime_id != self.regime_id:
            raise ValueError(
                f"case {self.case_id!r} regime mismatch: "
                f"declared={self.regime_id!r}, market={regime.regime_id!r}."
            )
        expected_partition = regime.regime_id.rsplit("_", 1)[-1]
        if self.partition_id != expected_partition:
            raise ValueError(
                f"case {self.case_id!r} partition_id does not match market regime."
            )
        horizon = len(delivery_day_calendar(scope, self.delivery_day))
        if horizon != self.expected_horizon:
            raise ValueError(
                f"case {self.case_id!r} expected_horizon={self.expected_horizon} "
                f"but A1 market calendar has {horizon}."
            )

    def to_dict(self) -> dict[str, object]:
        return {
            "case_id": self.case_id,
            "delivery_day": self.delivery_day,
            "regime_id": self.regime_id,
            "partition_id": self.partition_id,
            "context_length": self.context_length,
            "seasonal_period": self.seasonal_period,
            "expected_horizon": self.expected_horizon,
        }


DE_LU_REAL_DATA_SMOKE_CASES = (
    ElectricityRealSmokeCase(
        case_id="h60_normal",
        delivery_day="2024-01-15",
        regime_id="de_lu_sdac_h60",
        partition_id="h60",
        context_length=168,
        seasonal_period=24,
        expected_horizon=24,
    ),
    ElectricityRealSmokeCase(
        case_id="h60_dst_long",
        delivery_day="2024-10-27",
        regime_id="de_lu_sdac_h60",
        partition_id="h60",
        context_length=168,
        seasonal_period=24,
        expected_horizon=25,
    ),
    ElectricityRealSmokeCase(
        case_id="m15_normal",
        delivery_day="2026-01-15",
        regime_id="de_lu_sdac_m15",
        partition_id="m15",
        context_length=672,
        seasonal_period=96,
        expected_horizon=96,
    ),
    ElectricityRealSmokeCase(
        case_id="m15_dst_long",
        delivery_day="2025-10-26",
        regime_id="de_lu_sdac_m15",
        partition_id="m15",
        context_length=672,
        seasonal_period=96,
        expected_horizon=100,
    ),
    ElectricityRealSmokeCase(
        case_id="m15_dst_short",
        delivery_day="2026-03-29",
        regime_id="de_lu_sdac_m15",
        partition_id="m15",
        context_length=672,
        seasonal_period=96,
        expected_horizon=92,
    ),
)


def validate_real_smoke_case_matrix(
    cases: tuple[ElectricityRealSmokeCase, ...] = DE_LU_REAL_DATA_SMOKE_CASES,
    *,
    scope: ElectricityMarketScope = DE_LU_DAY_AHEAD_SCOPE,
) -> None:
    if not isinstance(cases, tuple) or not cases:
        raise ValueError("real-data smoke cases must be a non-empty tuple.")
    if not all(isinstance(case, ElectricityRealSmokeCase) for case in cases):
        raise TypeError("real-data smoke cases must contain ElectricityRealSmokeCase values.")
    case_ids = [case.case_id for case in cases]
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("real-data smoke case_id values must be unique.")
    for case in cases:
        case.validate_against_scope(scope)


@dataclass(frozen=True)
class ElectricityRealSmokeObservation:
    """One committed baseline forecast/evaluation fact from the A6 smoke run."""

    case_id: str
    model_name: str
    horizon: int
    task_fingerprint: str
    request_fingerprint: str
    job_id: str
    model_route_fingerprint: str
    forecast_artifact_sha256: str
    target_fingerprint: str
    evaluation_evidence_id: str
    metrics: tuple[tuple[str, float], ...]

    def __post_init__(self) -> None:
        for label in ("case_id", "model_name"):
            value = getattr(self, label)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, value.strip())
        if type(self.horizon) is not int or self.horizon < 1:
            raise ValueError("horizon must be a positive integer.")
        for label in (
            "task_fingerprint",
            "request_fingerprint",
            "job_id",
            "model_route_fingerprint",
            "forecast_artifact_sha256",
            "target_fingerprint",
            "evaluation_evidence_id",
        ):
            validate_sha256_hex(getattr(self, label), label=label)
        metrics = tuple(sorted((str(name), float(value)) for name, value in self.metrics))
        if not metrics or len(metrics) != len({name for name, _ in metrics}):
            raise ValueError("metrics must be non-empty and unique by metric name.")
        if {name for name, _ in metrics} != {"mae", "rmse"}:
            raise ValueError("A6 smoke observations require exactly mae and rmse.")
        if any(value < 0.0 for _, value in metrics):
            raise ValueError("A6 smoke metric values must be non-negative.")
        object.__setattr__(self, "metrics", metrics)

    def to_dict(self) -> dict[str, object]:
        return {
            "case_id": self.case_id,
            "model_name": self.model_name,
            "horizon": self.horizon,
            "task_fingerprint": self.task_fingerprint,
            "request_fingerprint": self.request_fingerprint,
            "job_id": self.job_id,
            "model_route_fingerprint": self.model_route_fingerprint,
            "forecast_artifact_sha256": self.forecast_artifact_sha256,
            "target_fingerprint": self.target_fingerprint,
            "evaluation_evidence_id": self.evaluation_evidence_id,
            "metrics": {name: value for name, value in self.metrics},
        }


@dataclass(frozen=True)
class ElectricityRealDataSmokeEvidence:
    """Identity-bound evidence that one A5 freeze traversed the real runtime path."""

    freeze_id: str
    freeze_sha256: str
    partition_revisions: tuple[tuple[str, str], ...]
    cases: tuple[ElectricityRealSmokeCase, ...]
    observations: tuple[ElectricityRealSmokeObservation, ...]
    schema_version: int = _REAL_SMOKE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != _REAL_SMOKE_SCHEMA_VERSION:
            raise ValueError(
                f"real-data smoke schema_version must be {_REAL_SMOKE_SCHEMA_VERSION}."
            )
        validate_sha256_hex(self.freeze_sha256, label="freeze_sha256")
        if self.freeze_id != f"sha256:{self.freeze_sha256}":
            raise ValueError("freeze_id must be derived from freeze_sha256.")
        revisions = tuple(sorted(self.partition_revisions))
        if not revisions or len(revisions) != len({name for name, _ in revisions}):
            raise ValueError("partition_revisions must be non-empty and unique.")
        for partition_id, revision in revisions:
            if not partition_id:
                raise ValueError("partition_id must be non-empty.")
            if not revision.startswith("sha256:"):
                raise ValueError("partition data_revision must use sha256:<hex> form.")
            validate_sha256_hex(revision.removeprefix("sha256:"), label="data_revision")
        object.__setattr__(self, "partition_revisions", revisions)

        cases = tuple(self.cases)
        validate_real_smoke_case_matrix(cases)
        object.__setattr__(self, "cases", cases)
        known_cases = {case.case_id: case for case in cases}

        observations = tuple(
            sorted(self.observations, key=lambda item: (item.case_id, item.model_name))
        )
        expected = {(case.case_id, model) for case in cases for model in ("last_value", "seasonal_naive")}
        actual = {(item.case_id, item.model_name) for item in observations}
        if actual != expected or len(observations) != len(expected):
            raise ValueError("A6 evidence must contain both baselines exactly once for every case.")
        for item in observations:
            if item.horizon != known_cases[item.case_id].expected_horizon:
                raise ValueError("observation horizon does not match its A1 smoke case.")
        object.__setattr__(self, "observations", observations)

    def identity_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "station": "A6_real_data_smoke",
            "freeze_id": self.freeze_id,
            "freeze_sha256": self.freeze_sha256,
            "partition_revisions": dict(self.partition_revisions),
            "cases": [case.to_dict() for case in self.cases],
            "observations": [item.to_dict() for item in self.observations],
        }

    @property
    def evidence_sha256(self) -> str:
        return fingerprint_json(self.identity_payload())

    @property
    def evidence_id(self) -> str:
        return f"sha256:{self.evidence_sha256}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "evidence_sha256": self.evidence_sha256,
            **self.identity_payload(),
        }


def real_data_smoke_evidence_from_payload(
    payload: dict[str, Any],
) -> ElectricityRealDataSmokeEvidence:
    """Parse and self-verify one captured A6 smoke-evidence JSON document."""

    if not isinstance(payload, dict):
        raise TypeError("real-data smoke payload must be a dict.")
    if payload.get("station") != "A6_real_data_smoke":
        raise ValueError("real-data smoke payload has wrong station.")
    raw_revisions = payload.get("partition_revisions")
    raw_cases = payload.get("cases")
    raw_observations = payload.get("observations")
    if not isinstance(raw_revisions, dict):
        raise ValueError("partition_revisions must be a JSON object.")
    if not isinstance(raw_cases, list) or not isinstance(raw_observations, list):
        raise ValueError("real-data smoke cases/observations must be JSON lists.")

    cases = tuple(ElectricityRealSmokeCase(**item) for item in raw_cases)
    observations = []
    for item in raw_observations:
        metrics = item.get("metrics")
        if not isinstance(metrics, dict):
            raise ValueError("real-data smoke observation metrics must be an object.")
        kwargs = {key: value for key, value in item.items() if key != "metrics"}
        observations.append(
            ElectricityRealSmokeObservation(
                **kwargs,
                metrics=tuple((str(name), float(value)) for name, value in metrics.items()),
            )
        )

    evidence = ElectricityRealDataSmokeEvidence(
        freeze_id=payload["freeze_id"],
        freeze_sha256=payload["freeze_sha256"],
        partition_revisions=tuple(
            (str(name), str(value)) for name, value in raw_revisions.items()
        ),
        cases=cases,
        observations=tuple(observations),
        schema_version=payload["schema_version"],
    )
    if payload.get("evidence_sha256") != evidence.evidence_sha256:
        raise ValueError("declared A6 evidence_sha256 is inconsistent.")
    if payload.get("evidence_id") != evidence.evidence_id:
        raise ValueError("declared A6 evidence_id is inconsistent.")
    return evidence
