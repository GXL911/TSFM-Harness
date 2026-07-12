"""Forecast semantics that are independent of backend provenance."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class InputLayout(str, Enum):
    """How the public ``X[L, F]`` matrix is presented to the backend."""

    JOINT_MATRIX = "joint_matrix"
    FEATURE_AS_ITEM = "feature_as_item"
    TARGET_COVARIATE_TABLE = "target_with_covariates"
    MULTISERIES_API = "api_multiseries"


class CrossFeatureSemantics(str, Enum):
    """Whether and how a backend can model relationships across features."""

    LEARNED_JOINT = "learned_joint"
    SHARED_MODEL_INDEPENDENT = "shared_model_independent"
    RULE_INDEPENDENT = "rule_independent"
    UNKNOWN = "unknown"


class UncertaintySource(str, Enum):
    """Where probabilistic forecast intervals/quantiles come from."""

    NATIVE_QUANTILES = "native_quantiles"
    NATIVE_DISTRIBUTION = "native_distribution"
    EMPIRICAL_RESIDUAL_QUANTILES = "empirical_residual_quantiles"
    POINT_ONLY = "point_only"


@dataclass(frozen=True)
class ForecastSemantics:
    """Machine-checkable semantics for a ``ForecastResult``."""

    input_layout: InputLayout
    cross_feature_semantics: CrossFeatureSemantics
    uncertainty_source: UncertaintySource
    uses_future_covariates: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "input_layout", InputLayout(self.input_layout))
        object.__setattr__(
            self,
            "cross_feature_semantics",
            CrossFeatureSemantics(self.cross_feature_semantics),
        )
        object.__setattr__(
            self,
            "uncertainty_source",
            UncertaintySource(self.uncertainty_source),
        )
        if not isinstance(self.uses_future_covariates, bool):
            raise TypeError("uses_future_covariates must be bool.")
