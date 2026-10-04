from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import numpy as np

from tsfm_lab.tasks.origin import ForecastOrigin

METRIC_RECORD_SCHEMA_VERSION = 1


class MetricFamily(str, Enum):
    POINT_ACCURACY = "point_accuracy"
    PROBABILISTIC_ACCURACY = "probabilistic_accuracy"
    CALIBRATION = "calibration"
    ROBUSTNESS = "robustness"
    EFFICIENCY = "efficiency"
    PROTOCOL_COMPLIANCE = "protocol_compliance"


class MetricStatus(str, Enum):
    COMPUTED = "computed"
    NOT_APPLICABLE = "not_applicable"
    FAILED = "failed"


class ReductionKind(str, Enum):
    """How additive sufficient statistics become a metric value."""

    MEAN = "mean"
    ROOT_MEAN = "root_mean"
    RATIO = "ratio"
    NONE = "none"


def finalize_reduction(
    kind: ReductionKind,
    *,
    numerator: float,
    normalizer: float,
) -> float:
    kind = ReductionKind(kind)
    if not np.isfinite(numerator):
        raise ValueError("numerator must be finite.")
    if not np.isfinite(normalizer) or normalizer <= 0.0:
        raise ValueError("normalizer must be finite and positive.")

    ratio = numerator / normalizer
    if kind in {ReductionKind.MEAN, ReductionKind.RATIO}:
        return float(ratio)
    if kind is ReductionKind.ROOT_MEAN:
        if ratio < 0.0:
            raise ValueError("root_mean requires a non-negative normalized statistic.")
        return float(np.sqrt(ratio))
    raise ValueError("ReductionKind.NONE cannot finalize sufficient statistics.")


def _canonical_json(raw: dict[str, Any]) -> str:
    return json.dumps(
        raw,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def _validate_dimensions(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise TypeError("dimensions must be a dict.")
    try:
        return json.loads(_canonical_json(raw))
    except (TypeError, ValueError) as exc:
        raise TypeError("dimensions must contain canonical JSON values.") from exc


def _validate_sha256(value: str, *, label: str) -> None:
    if not isinstance(value, str) or len(value) != 64:
        raise ValueError(f"{label} must be a 64-character SHA-256 hex digest.")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{label} must be hexadecimal.") from exc


@dataclass(frozen=True)
class MetricRecord:
    """One identity-rich metric fact for one committed forecast job.

    Computed records retain additive sufficient statistics. ``numerator`` and
    ``normalizer`` are the quantities that may be summed across compatible
    origins before the metric reduction is re-applied. ``sample_count`` is
    retained separately as evidence and must not be confused with a ratio
    metric's mathematical denominator.
    """

    run_id: str
    job_id: str
    task_fingerprint: str
    request_fingerprint: str
    model_route_fingerprint: str
    runtime_policy_fingerprint: str
    target_fingerprint: str
    forecast_artifact_sha256: str
    series_key: tuple[str, ...]
    origin: ForecastOrigin
    metric_name: str
    metric_spec_fingerprint: str
    family: MetricFamily
    value: float | None
    numerator: float | None
    normalizer: float | None
    sample_count: int
    reduction: ReductionKind
    status: MetricStatus = MetricStatus.COMPUTED
    reason: str | None = None
    metric_version: str = "1"
    dimensions: dict[str, Any] = field(default_factory=dict)
    record_id: str = field(init=False)
    schema_version: int = METRIC_RECORD_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != METRIC_RECORD_SCHEMA_VERSION:
            raise ValueError(
                f"schema_version must be {METRIC_RECORD_SCHEMA_VERSION}."
            )
        for label, value in (
            ("run_id", self.run_id),
            ("job_id", self.job_id),
            ("task_fingerprint", self.task_fingerprint),
            ("request_fingerprint", self.request_fingerprint),
            ("model_route_fingerprint", self.model_route_fingerprint),
            ("runtime_policy_fingerprint", self.runtime_policy_fingerprint),
            ("target_fingerprint", self.target_fingerprint),
            ("metric_name", self.metric_name),
            ("metric_version", self.metric_version),
        ):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{label} must be a non-empty string.")
        _validate_sha256(
            self.forecast_artifact_sha256,
            label="forecast_artifact_sha256",
        )
        _validate_sha256(
            self.metric_spec_fingerprint,
            label="metric_spec_fingerprint",
        )
        if not isinstance(self.series_key, tuple) or not all(
            isinstance(value, str) for value in self.series_key
        ):
            raise TypeError("series_key must be a tuple of strings.")
        if not isinstance(self.origin, ForecastOrigin):
            raise TypeError("origin must be a ForecastOrigin.")
        object.__setattr__(self, "family", MetricFamily(self.family))
        object.__setattr__(self, "reduction", ReductionKind(self.reduction))
        object.__setattr__(self, "status", MetricStatus(self.status))
        canonical_dimensions = _validate_dimensions(self.dimensions)
        object.__setattr__(self, "dimensions", canonical_dimensions)

        if self.status is MetricStatus.COMPUTED:
            if self.value is None or not np.isfinite(self.value):
                raise ValueError("computed metric value must be finite.")
            if self.numerator is None or not np.isfinite(self.numerator):
                raise ValueError("computed metric numerator must be finite.")
            if (
                self.normalizer is None
                or not np.isfinite(self.normalizer)
                or self.normalizer <= 0.0
            ):
                raise ValueError("computed metric normalizer must be finite and positive.")
            if type(self.sample_count) is not int or self.sample_count < 1:
                raise ValueError("computed metric sample_count must be a positive integer.")
            if self.reduction is ReductionKind.NONE:
                raise ValueError("computed metric requires reduction semantics.")
            if self.reason is not None:
                raise ValueError("computed metric must not carry a failure reason.")
            expected = finalize_reduction(
                self.reduction,
                numerator=float(self.numerator),
                normalizer=float(self.normalizer),
            )
            if not np.isclose(expected, self.value, rtol=1e-12, atol=1e-12):
                raise ValueError(
                    "metric value does not match its sufficient statistics/reduction."
                )
        else:
            if (
                self.value is not None
                or self.numerator is not None
                or self.normalizer is not None
                or self.sample_count != 0
            ):
                raise ValueError(
                    "non-computed metrics must use value/numerator/normalizer=None "
                    "and sample_count=0."
                )
            if self.reduction is not ReductionKind.NONE:
                raise ValueError("non-computed metrics must use reduction=none.")
            if not isinstance(self.reason, str) or not self.reason.strip():
                raise ValueError("non-computed metrics require a non-empty reason.")
            object.__setattr__(self, "reason", self.reason.strip())

        object.__setattr__(self, "record_id", self.compute_record_id())

    @property
    def is_computed(self) -> bool:
        return self.status is MetricStatus.COMPUTED

    def identity_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "job_id": self.job_id,
            "task_fingerprint": self.task_fingerprint,
            "request_fingerprint": self.request_fingerprint,
            "model_route_fingerprint": self.model_route_fingerprint,
            "runtime_policy_fingerprint": self.runtime_policy_fingerprint,
            "target_fingerprint": self.target_fingerprint,
            "forecast_artifact_sha256": self.forecast_artifact_sha256,
            "series_key": list(self.series_key),
            "origin": {
                "target_start_index": self.origin.target_start_index,
                "timestamp": self.origin.timestamp,
                "origin_id": self.origin.origin_id,
            },
            "metric_name": self.metric_name,
            "metric_version": self.metric_version,
            "metric_spec_fingerprint": self.metric_spec_fingerprint,
            "family": self.family.value,
            "status": self.status.value,
            "reason": self.reason,
            "value": None if self.value is None else float(self.value),
            "numerator": None if self.numerator is None else float(self.numerator),
            "normalizer": None if self.normalizer is None else float(self.normalizer),
            "sample_count": self.sample_count,
            "reduction": self.reduction.value,
            "dimensions": self.dimensions,
        }

    def compute_record_id(self) -> str:
        return hashlib.sha256(
            _canonical_json(self.identity_payload()).encode("utf-8")
        ).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {**self.identity_payload(), "record_id": self.record_id}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "MetricRecord":
        """Replay serialized metric facts and verify their redundant identity."""

        if not isinstance(raw, dict):
            raise TypeError("metric record must be a dict.")
        values = dict(raw)
        expected_id = values.pop("record_id", None)
        if expected_id is None:
            raise ValueError("serialized metric record requires record_id.")
        values["origin"] = ForecastOrigin(**values["origin"])
        values["series_key"] = tuple(values["series_key"])
        record = cls(**values)
        if record.record_id != expected_id:
            raise ValueError("serialized metric record identity mismatch.")
        return record
