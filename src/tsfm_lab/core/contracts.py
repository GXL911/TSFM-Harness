"""Shared project-level contracts.

This module is the small single source of truth for symbolic contract fields
used by adapters, metadata builders, reference-result validators, and docs.
It intentionally stays lightweight: no optional backend dependency should be
imported here.
"""

from __future__ import annotations


CORE_METADATA_KEYS = {
    "backend",
    "model_id",
    "input_contract",
    "model_family",
    "current_adapter_variant",
}

# Machine-checkable fake-holdout reference schema. Keeping the field lists here
# prevents scripts, tests, and docs from drifting into separate contracts.
REQUIRED_REFERENCE_TOP_LEVEL_FIELDS = {
    "artifact_kind",
    "benchmark_name",
    "setup",
    "results",
    "input_contract",
    "interpretation_policy",
}

REQUIRED_REFERENCE_RESULT_FIELDS = {
    "model_name",
    "display_name",
    "backend",
    "environment",
    "forecast_semantics",
    "metrics",
    "point_kind",
}

REQUIRED_METRICS = {
    "mae",
    "rmse",
    "mean_pinball_loss",
    "coverage_80",
    "width_80",
}

SYNTHETIC_DIAGNOSTIC_ARTIFACT_KIND = "synthetic_diagnostic_reference"
FAKE_HOLDOUT_BENCHMARK_NAME = "fake_holdout"
