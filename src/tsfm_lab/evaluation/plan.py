from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import numpy as np


def _normalize_json(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not np.isfinite(value):
            raise ValueError("metric parameters must contain only finite floats.")
        return value
    if isinstance(value, np.generic):
        return _normalize_json(value.item())
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise TypeError("metric parameter keys must be strings.")
        return {key: _normalize_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize_json(item) for item in value]
    raise TypeError(f"unsupported metric parameter type: {type(value).__name__}.")


def _canonical_json(raw: dict[str, Any]) -> str:
    normalized = _normalize_json(raw)
    return json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


@dataclass(frozen=True)
class MetricSpec:
    """Versioned metric identity plus canonical configuration."""

    name: str
    version: str = "1"
    params_json: str = "{}"

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("metric name must be a non-empty string.")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("metric version must be a non-empty string.")
        object.__setattr__(self, "name", self.name.strip())
        object.__setattr__(self, "version", self.version.strip())
        try:
            params = json.loads(self.params_json)
        except json.JSONDecodeError as exc:
            raise ValueError("params_json must contain valid JSON.") from exc
        if not isinstance(params, dict):
            raise TypeError("params_json must encode a JSON object.")
        object.__setattr__(self, "params_json", _canonical_json(params))

    @classmethod
    def from_dict(
        cls,
        name: str,
        *,
        version: str = "1",
        params: dict[str, Any] | None = None,
    ) -> MetricSpec:
        return cls(
            name=name,
            version=version,
            params_json=_canonical_json(params or {}),
        )

    @property
    def params(self) -> dict[str, Any]:
        return dict(json.loads(self.params_json))

    def identity_payload(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "params": self.params,
        }

    def fingerprint(self) -> str:
        return hashlib.sha256(
            _canonical_json(self.identity_payload()).encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True)
class EvaluationPlan:
    """Immutable requested metric set for one evaluation pass."""

    metrics: tuple[MetricSpec, ...]
    plan_name: str = "default"
    schema_version: int = 1

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ValueError("evaluation plan schema_version must be 1.")
        if not isinstance(self.plan_name, str) or not self.plan_name.strip():
            raise ValueError("plan_name must be a non-empty string.")
        object.__setattr__(self, "plan_name", self.plan_name.strip())
        if not isinstance(self.metrics, tuple) or not self.metrics:
            raise ValueError("metrics must be a non-empty tuple of MetricSpec objects.")
        if not all(isinstance(metric, MetricSpec) for metric in self.metrics):
            raise TypeError("metrics must contain only MetricSpec objects.")
        fingerprints = [metric.fingerprint() for metric in self.metrics]
        if len(fingerprints) != len(set(fingerprints)):
            raise ValueError("evaluation plan contains duplicate metric specs.")

    def identity_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "plan_name": self.plan_name,
            "metrics": [metric.identity_payload() for metric in self.metrics],
        }

    def canonical_json(self) -> str:
        return _canonical_json(self.identity_payload())

    def fingerprint(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()


def default_evaluation_plan(*, mase_seasonality: int | None = None) -> EvaluationPlan:
    metrics = [
        MetricSpec.from_dict("mae"),
        MetricSpec.from_dict("rmse"),
        MetricSpec.from_dict("mean_pinball_loss"),
        MetricSpec.from_dict("mean_weighted_quantile_loss"),
        MetricSpec.from_dict(
            "interval_coverage",
            params={"lower_quantile": 0.1, "upper_quantile": 0.9},
        ),
        MetricSpec.from_dict(
            "interval_width",
            params={"lower_quantile": 0.1, "upper_quantile": 0.9},
        ),
        MetricSpec.from_dict("quantile_crossing_rate"),
    ]
    if mase_seasonality is not None:
        if type(mase_seasonality) is not int or mase_seasonality < 1:
            raise ValueError("mase_seasonality must be None or a positive integer.")
        metrics.append(
            MetricSpec.from_dict("mase", params={"seasonality": mase_seasonality})
        )
    return EvaluationPlan(metrics=tuple(metrics), plan_name="default")
