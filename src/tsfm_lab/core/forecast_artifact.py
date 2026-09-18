from __future__ import annotations

import json
from enum import Enum
from typing import Any

import numpy as np

from tsfm_lab._internal.canonical import canonical_json, sha256_bytes
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.core.semantics import ForecastSemantics

FORECAST_ARTIFACT_SCHEMA_VERSION = 1


def _normalize_json(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not np.isfinite(value):
            raise ValueError("metadata floats must be finite.")
        return value
    if isinstance(value, np.generic):
        return _normalize_json(value.item())
    if isinstance(value, np.ndarray):
        return _normalize_json(value.tolist())
    if isinstance(value, Enum):
        return _normalize_json(value.value)
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise TypeError("metadata dict keys must be strings.")
        return {key: _normalize_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize_json(item) for item in value]
    raise TypeError(f"unsupported metadata value type: {type(value).__name__}.")


def forecast_result_to_artifact_dict(result: ForecastResult) -> dict[str, Any]:
    """Return the canonical JSON-ready forecast artifact payload."""

    if not isinstance(result, ForecastResult):
        raise TypeError("result must be a ForecastResult.")
    result.validate()

    return {
        "schema_version": FORECAST_ARTIFACT_SCHEMA_VERSION,
        "point": {
            "dtype": result.point.dtype.name,
            "values": result.point.tolist(),
        },
        "quantiles": {
            "dtype": result.quantiles.dtype.name,
            "values": result.quantiles.tolist(),
        },
        "quantile_levels": [float(value) for value in result.quantile_levels],
        "model_name": result.model_name,
        "feature_names": list(result.feature_names),
        "point_kind": result.point_kind.value,
        "semantics": {
            "input_layout": result.semantics.input_layout.value,
            "cross_feature_semantics": result.semantics.cross_feature_semantics.value,
            "uncertainty_source": result.semantics.uncertainty_source.value,
            "uses_future_covariates": result.semantics.uses_future_covariates,
        },
        "metadata": _normalize_json(result.metadata),
    }


def forecast_result_artifact_bytes(result: ForecastResult) -> bytes:
    """Serialize a forecast result into deterministic canonical JSON bytes."""

    return canonical_json(forecast_result_to_artifact_dict(result)).encode("utf-8")


def forecast_artifact_sha256(data: bytes) -> str:
    return sha256_bytes(data)


def forecast_result_from_artifact_bytes(data: bytes) -> ForecastResult:
    """Decode and validate one canonical forecast artifact."""

    if not isinstance(data, bytes):
        raise TypeError("data must be bytes.")
    try:
        raw = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("forecast artifact must contain valid UTF-8 JSON.") from exc
    if not isinstance(raw, dict):
        raise TypeError("forecast artifact root must be a JSON object.")
    if raw.get("schema_version") != FORECAST_ARTIFACT_SCHEMA_VERSION:
        raise ValueError(
            f"forecast artifact schema_version must be {FORECAST_ARTIFACT_SCHEMA_VERSION}."
        )

    point_raw = raw.get("point")
    quantiles_raw = raw.get("quantiles")
    semantics_raw = raw.get("semantics")
    if not isinstance(point_raw, dict) or not isinstance(quantiles_raw, dict):
        raise TypeError("point and quantiles must be JSON objects.")
    if not isinstance(semantics_raw, dict):
        raise TypeError("semantics must be a JSON object.")

    try:
        point = np.asarray(point_raw["values"], dtype=np.dtype(point_raw["dtype"]))
        quantile_levels = [float(value) for value in raw["quantile_levels"]]
        quantile_values = quantiles_raw["values"]
        quantile_dtype = np.dtype(quantiles_raw["dtype"])
        if not quantile_levels and quantile_values == [] and point.ndim == 2:
            quantiles = np.empty((0, point.shape[0], point.shape[1]), dtype=quantile_dtype)
        else:
            quantiles = np.asarray(quantile_values, dtype=quantile_dtype)
        result = ForecastResult(
            point=point,
            quantiles=quantiles,
            quantile_levels=quantile_levels,
            model_name=str(raw["model_name"]),
            feature_names=[str(value) for value in raw["feature_names"]],
            point_kind=PointKind(raw["point_kind"]),
            semantics=ForecastSemantics(**semantics_raw),
            metadata=dict(raw.get("metadata", {})),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("forecast artifact contents are invalid.") from exc

    result.validate()
    return result
