from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np
import pandas as pd

from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.tasks.origin import ForecastOrigin

REQUEST_SCHEMA_VERSION = 1


def _json_scalar(value: object) -> object:
    if isinstance(value, np.generic):
        value = value.item()
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not np.isfinite(value):
            return None
        return value
    if hasattr(value, "isoformat"):
        return str(value.isoformat())
    raise TypeError(f"value {value!r} is not JSON-serializable by the runtime codec.")


def _encode_numeric_frame(frame: pd.DataFrame, *, allow_missing: bool) -> dict[str, Any]:
    rows: list[list[float | None]] = []
    for row in frame.to_numpy().tolist():
        encoded_row: list[float | None] = []
        for raw in row:
            value = float(raw)
            if np.isnan(value):
                if not allow_missing:
                    raise ValueError("frame contains NaN where missing values are not allowed.")
                encoded_row.append(None)
            elif not np.isfinite(value):
                raise ValueError("frame contains Inf, which cannot be persisted.")
            else:
                encoded_row.append(value)
        rows.append(encoded_row)
    return {"columns": list(frame.columns), "values": rows}


def _decode_numeric_frame(raw: dict[str, Any]) -> pd.DataFrame:
    columns = tuple(raw["columns"])
    values = raw["values"]
    if not columns:
        return pd.DataFrame(index=range(len(values)))
    normalized = [
        [np.nan if value is None else float(value) for value in row]
        for row in values
    ]
    return pd.DataFrame(normalized, columns=columns)


def forecast_request_to_dict(request: ForecastRequest) -> dict[str, Any]:
    """Return a deterministic, ground-truth-free request payload."""

    if not isinstance(request, ForecastRequest):
        raise TypeError("request must be a ForecastRequest.")

    history_mask = request.history_available.astype(bool)
    return {
        "schema_version": REQUEST_SCHEMA_VERSION,
        "task_fingerprint": request.task_fingerprint,
        "origin": {
            "target_start_index": request.origin.target_start_index,
            "timestamp": request.origin.timestamp,
            "origin_id": request.origin.origin_id,
        },
        "series_key": [_json_scalar(value) for value in request.series_key],
        "horizon": request.horizon,
        "quantiles": list(request.quantiles),
        "frequency": request.frequency,
        "roles": {
            "target_columns": list(request.target_columns),
            "past_covariates": list(request.past_covariates),
            "future_covariates": list(request.future_covariates),
            "static_feature_names": list(request.static_feature_names),
        },
        "history": _encode_numeric_frame(request.history, allow_missing=True),
        "history_available": {
            "columns": list(history_mask.columns),
            "values": history_mask.to_numpy(dtype=bool).tolist(),
        },
        "future_known": _encode_numeric_frame(request.future_known, allow_missing=False),
        "static_features": {
            key: _json_scalar(value)
            for key, value in sorted(request.static_features.items())
        },
    }


def forecast_request_from_dict(raw: dict[str, Any]) -> ForecastRequest:
    """Reconstruct a ForecastRequest from the durable JSON representation."""

    if not isinstance(raw, dict):
        raise TypeError("request payload must be a dict.")
    if raw.get("schema_version") != REQUEST_SCHEMA_VERSION:
        raise ValueError(f"request schema_version must be {REQUEST_SCHEMA_VERSION}.")

    origin_raw = raw["origin"]
    roles = raw["roles"]
    history = _decode_numeric_frame(raw["history"])
    history_available = pd.DataFrame(
        raw["history_available"]["values"],
        columns=raw["history_available"]["columns"],
        dtype=bool,
    )
    future_known = _decode_numeric_frame(raw["future_known"])

    return ForecastRequest(
        task_fingerprint=str(raw["task_fingerprint"]),
        origin=ForecastOrigin(
            target_start_index=int(origin_raw["target_start_index"]),
            timestamp=origin_raw.get("timestamp"),
            origin_id=origin_raw.get("origin_id"),
        ),
        series_key=tuple(raw["series_key"]),
        horizon=int(raw["horizon"]),
        quantiles=tuple(float(q) for q in raw["quantiles"]),
        frequency=raw.get("frequency"),
        target_columns=tuple(roles["target_columns"]),
        past_covariates=tuple(roles["past_covariates"]),
        future_covariates=tuple(roles["future_covariates"]),
        static_feature_names=tuple(roles["static_feature_names"]),
        history=history,
        history_available=history_available,
        future_known=future_known,
        static_features=dict(raw["static_features"]),
    )


def canonical_request_json(request: ForecastRequest) -> str:
    """Return the canonical JSON representation used for persistence and hashing."""

    return json.dumps(
        forecast_request_to_dict(request),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    )


def forecast_request_fingerprint(request: ForecastRequest) -> str:
    """Hash the exact model-legal request payload."""

    return hashlib.sha256(canonical_request_json(request).encode("utf-8")).hexdigest()
