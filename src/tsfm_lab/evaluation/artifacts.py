"""Compatibility re-export for the canonical forecast artifact codec.

The canonical owner lives in :mod:`tsfm_lab.core.forecast_artifact`. This
module remains temporarily so existing evaluation imports do not break during
the architecture-compression sprint.
"""

from tsfm_lab.core.forecast_artifact import (
    FORECAST_ARTIFACT_SCHEMA_VERSION,
    forecast_artifact_sha256,
    forecast_result_artifact_bytes,
    forecast_result_from_artifact_bytes,
    forecast_result_to_artifact_dict,
)

__all__ = [
    "FORECAST_ARTIFACT_SCHEMA_VERSION",
    "forecast_artifact_sha256",
    "forecast_result_artifact_bytes",
    "forecast_result_from_artifact_bytes",
    "forecast_result_to_artifact_dict",
]
