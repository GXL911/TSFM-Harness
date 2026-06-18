"""Shared project-level contracts.

This module is the small single source of truth for symbolic contract fields
used by adapters, metadata builders, reference-result validators, and docs.
It intentionally stays lightweight: no optional backend dependency should be
imported here.
"""

from __future__ import annotations


# Adapter input-mode taxonomy. These strings describe how an adapter consumes
# the public ``X[T, F]`` matrix internally; they are not leaderboard groups by
# themselves.
FEATURE_AS_ITEM_UNIVARIATE = "feature_as_item_univariate"
NATIVE_MULTIVARIATE = "native_multivariate"
TARGET_WITH_COVARIATES = "target_with_covariates"
API_MULTISERIES = "api_multiseries"
POINT_ONLY_FEATURE_AS_ITEM = "point_only_feature_as_item"

VALID_ADAPTER_INPUT_MODES = {
    FEATURE_AS_ITEM_UNIVARIATE,
    NATIVE_MULTIVARIATE,
    TARGET_WITH_COVARIATES,
    API_MULTISERIES,
    POINT_ONLY_FEATURE_AS_ITEM,
}

CORE_METADATA_KEYS = {
    "backend",
    "model_id",
    "adapter_input_mode",
    "input_contract",
    "uses_future_covariates",
    "native_multivariate_mode",
    "model_family",
    "current_adapter_variant",
    "point_forecast_source",
}

# Machine-checkable fake-holdout reference schema. Keeping the field lists here
# prevents scripts, tests, and docs from drifting into separate contracts.
REQUIRED_REFERENCE_TOP_LEVEL_FIELDS = {
    "benchmark_name",
    "setup",
    "results",
    "input_contract",
}

REQUIRED_REFERENCE_RESULT_FIELDS = {
    "model_name",
    "display_name",
    "backend",
    "environment",
    "adapter_input_mode",
    "model_family_capabilities",
    "metrics",
    "point_forecast_source",
    "result_file",
    "status",
}

REQUIRED_CAPABILITY_FIELDS = {
    "native_multivariate",
    "covariates",
    "probabilistic",
    "current_adapter_uses_family_capability",
    "notes",
}

REQUIRED_METRICS = {
    "mae",
    "rmse",
    "mean_pinball_loss",
    "coverage_80",
    "width_80",
}

FAKE_HOLDOUT_BENCHMARK_NAME = "fake_holdout"
