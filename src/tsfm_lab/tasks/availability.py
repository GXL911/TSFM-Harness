from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FeatureAvailabilityKind(str, Enum):
    """How a feature may legally be observed at a forecast origin."""

    TARGET = "target"
    OBSERVED = "observed"
    KNOWN_FUTURE = "known_future"
    STATIC = "static"


@dataclass(frozen=True)
class FeatureAvailabilityRule:
    """Availability contract for one task feature.

    ``publication_lag_steps`` records how many steps elapse before an observed
    value is available to the forecaster. ``max_future_steps`` records how far
    beyond the forecast origin the feature may legally be supplied. ``None``
    means no finite look-ahead limit is declared.
    """

    feature: str
    kind: FeatureAvailabilityKind
    publication_lag_steps: int = 0
    max_future_steps: int | None = 0

    def __post_init__(self) -> None:
        if not isinstance(self.feature, str) or not self.feature.strip():
            raise ValueError("feature must be a non-empty string.")
        object.__setattr__(self, "feature", self.feature.strip())
        object.__setattr__(self, "kind", FeatureAvailabilityKind(self.kind))

        if type(self.publication_lag_steps) is not int or self.publication_lag_steps < 0:
            raise ValueError("publication_lag_steps must be a non-negative integer.")

        if self.max_future_steps is not None and (
            type(self.max_future_steps) is not int or self.max_future_steps < 0
        ):
            raise ValueError("max_future_steps must be None or a non-negative integer.")

        if self.kind in {FeatureAvailabilityKind.TARGET, FeatureAvailabilityKind.OBSERVED}:
            if self.max_future_steps != 0:
                raise ValueError(f"{self.kind.value} features cannot expose future values.")
        elif self.kind is FeatureAvailabilityKind.STATIC:
            if self.publication_lag_steps != 0:
                raise ValueError("static features cannot have a publication lag.")
            if self.max_future_steps is not None:
                raise ValueError("static features must use max_future_steps=None.")
        elif (
            self.kind is FeatureAvailabilityKind.KNOWN_FUTURE
            and self.max_future_steps == 0
        ):
            raise ValueError("known_future features must expose at least one future step.")


@dataclass(frozen=True)
class InformationAvailabilityContract:
    """Machine-checkable information set available at each forecast origin."""

    rules: tuple[FeatureAvailabilityRule, ...]

    def __post_init__(self) -> None:
        rules = tuple(self.rules)
        object.__setattr__(self, "rules", rules)
        names = [rule.feature for rule in rules]
        if len(set(names)) != len(names):
            raise ValueError("availability rules must contain each feature at most once.")

    def rule_for(self, feature: str) -> FeatureAvailabilityRule:
        """Return the rule for ``feature`` or raise ``KeyError``."""

        for rule in self.rules:
            if rule.feature == feature:
                return rule
        raise KeyError(feature)

    def validate_horizon(self, horizon: int) -> None:
        """Reject known-future inputs whose declared look-ahead is too short."""

        if type(horizon) is not int or horizon < 1:
            raise ValueError("horizon must be a positive integer.")

        for rule in self.rules:
            if (
                rule.kind is FeatureAvailabilityKind.KNOWN_FUTURE
                and rule.max_future_steps is not None
                and rule.max_future_steps < horizon
            ):
                raise ValueError(
                    f"known_future feature {rule.feature!r} exposes only "
                    f"{rule.max_future_steps} future steps, shorter than horizon={horizon}."
                )
