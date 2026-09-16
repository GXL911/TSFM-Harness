from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any

from tsfm_lab.tasks.availability import (
    FeatureAvailabilityKind,
    InformationAvailabilityContract,
)
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin


@dataclass(frozen=True)
class ForecastTaskSpec:
    """Canonical, backend-independent forecasting task contract.

    The task specification describes *what* is being forecast and what
    information is legally available. It deliberately does not choose a model,
    scheduler, retry policy, or execution environment; those belong to later
    runtime layers.
    """

    task_id: str
    dataset: DatasetSpec
    horizon: int
    quantiles: tuple[float, ...] = (0.1, 0.5, 0.9)
    context_length: int | None = None
    availability: InformationAvailabilityContract | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("task_id must be a non-empty string.")
        object.__setattr__(self, "task_id", self.task_id.strip())

        if not isinstance(self.dataset, DatasetSpec):
            raise TypeError("dataset must be a DatasetSpec.")

        if type(self.horizon) is not int or self.horizon < 1:
            raise ValueError("horizon must be a positive integer.")

        if self.context_length is not None and (
            type(self.context_length) is not int or self.context_length < 1
        ):
            raise ValueError("context_length must be None or a positive integer.")

        quantiles = tuple(float(q) for q in self.quantiles)
        if not quantiles:
            raise ValueError("quantiles must contain at least one level.")
        if any(not 0.0 < q < 1.0 for q in quantiles):
            raise ValueError("all quantiles must lie strictly inside (0, 1).")
        if tuple(sorted(set(quantiles))) != quantiles:
            raise ValueError("quantiles must be sorted and unique.")
        object.__setattr__(self, "quantiles", quantiles)

        availability = self.availability or self.dataset.default_availability_contract()
        if not isinstance(availability, InformationAvailabilityContract):
            raise TypeError("availability must be an InformationAvailabilityContract.")

        expected = set(
            self.dataset.target_columns
            + self.dataset.past_covariates
            + self.dataset.future_covariates
            + self.dataset.static_features
        )
        actual = {rule.feature for rule in availability.rules}
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            raise ValueError(
                "availability contract does not match dataset schema; "
                f"missing={missing}, extra={extra}."
            )

        for feature in self.dataset.target_columns:
            if availability.rule_for(feature).kind is not FeatureAvailabilityKind.TARGET:
                raise ValueError(f"target {feature!r} must have TARGET availability.")
        for feature in self.dataset.past_covariates:
            if availability.rule_for(feature).kind is not FeatureAvailabilityKind.OBSERVED:
                raise ValueError(f"past covariate {feature!r} must have OBSERVED availability.")
        for feature in self.dataset.future_covariates:
            if availability.rule_for(feature).kind is not FeatureAvailabilityKind.KNOWN_FUTURE:
                raise ValueError(
                    f"future covariate {feature!r} must have KNOWN_FUTURE availability."
                )
        for feature in self.dataset.static_features:
            if availability.rule_for(feature).kind is not FeatureAvailabilityKind.STATIC:
                raise ValueError(f"static feature {feature!r} must have STATIC availability.")

        availability.validate_horizon(self.horizon)
        object.__setattr__(self, "availability", availability)

    def validate_origin(self, origin: ForecastOrigin, *, total_length: int) -> None:
        """Validate one origin against this task's horizon and context requirements."""

        if not isinstance(origin, ForecastOrigin):
            raise TypeError("origin must be a ForecastOrigin.")
        origin.validate_window(
            total_length=total_length,
            horizon=self.horizon,
            context_length=self.context_length,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation for manifests and run state."""

        return asdict(self)

    def canonical_json(self) -> str:
        """Return deterministic JSON used to identify the semantic task contract."""

        return json.dumps(
            self.to_dict(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        )

    def fingerprint(self) -> str:
        """Return a stable SHA-256 fingerprint of the canonical task contract."""

        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()
