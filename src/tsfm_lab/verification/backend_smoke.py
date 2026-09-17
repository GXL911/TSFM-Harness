"""Schema validation for real-backend checkpoint smoke evidence."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    InputLayout,
    UncertaintySource,
)

EVIDENCE_SCHEMA_VERSION = 1
EVIDENCE_KIND = "backend_checkpoint_smoke"
CHECK_STATUSES = {"passed", "failed", "not_run"}

REQUIRED_TOP_LEVEL_FIELDS = {
    "schema_version",
    "evidence_kind",
    "model_name",
    "model_id",
    "created_at_utc",
    "repository",
    "environment",
    "request",
    "response",
    "checks",
    "elapsed_seconds",
    "status",
}

REQUIRED_CHECKS = {
    "real_package_import",
    "checkpoint_smoke",
    "clean_environment_reproduction",
    "real_data_protocol",
}


def load_evidence_manifest(path: Path) -> dict[str, Any]:
    """Load and validate one evidence manifest."""

    with path.open("r", encoding="utf-8") as f:
        manifest = json.load(f)
    validate_evidence_manifest(manifest)
    return manifest


def _require_fields(raw: dict[str, Any], required: set[str], *, label: str) -> None:
    missing = sorted(required - set(raw))
    if missing:
        raise ValueError(f"{label} is missing required fields: {missing}.")


def _positive_int(value: Any, *, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} must be a positive integer.")
    return value


def _shape(value: Any, *, rank: int, label: str) -> list[int]:
    if not isinstance(value, list) or len(value) != rank:
        raise ValueError(f"{label} must be a length-{rank} list.")
    for index, dim in enumerate(value):
        _positive_int(dim, label=f"{label}[{index}]")
    return value


def validate_evidence_manifest(manifest: dict[str, Any]) -> None:
    """Validate evidence without inferring facts that are not in the artifact."""

    if not isinstance(manifest, dict):
        raise ValueError("evidence manifest must be a dict.")
    _require_fields(manifest, REQUIRED_TOP_LEVEL_FIELDS, label="evidence manifest")

    if manifest["schema_version"] != EVIDENCE_SCHEMA_VERSION:
        raise ValueError(f"schema_version must be {EVIDENCE_SCHEMA_VERSION}.")
    if manifest["evidence_kind"] != EVIDENCE_KIND:
        raise ValueError(f"evidence_kind must be {EVIDENCE_KIND!r}.")
    if manifest["status"] not in {"passed", "failed"}:
        raise ValueError("status must be 'passed' or 'failed'.")
    if not isinstance(manifest["model_name"], str) or not manifest["model_name"]:
        raise ValueError("model_name must be a non-empty string.")
    if manifest["model_id"] is not None and (
        not isinstance(manifest["model_id"], str) or not manifest["model_id"]
    ):
        raise ValueError("model_id must be a non-empty string or null.")

    try:
        datetime.fromisoformat(str(manifest["created_at_utc"]).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("created_at_utc must be ISO-8601.") from exc

    repository = manifest["repository"]
    if not isinstance(repository, dict):
        raise ValueError("repository must be a dict.")
    _require_fields(repository, {"commit", "dirty"}, label="repository")
    if not isinstance(repository["commit"], str) or not repository["commit"]:
        raise ValueError("repository.commit must be a non-empty string.")
    if not isinstance(repository["dirty"], bool):
        raise ValueError("repository.dirty must be bool.")

    environment = manifest["environment"]
    if not isinstance(environment, dict):
        raise ValueError("environment must be a dict.")
    _require_fields(
        environment,
        {"python", "platform", "packages", "device", "dtype"},
        label="environment",
    )
    if not isinstance(environment["packages"], dict):
        raise ValueError("environment.packages must be a dict.")

    request = manifest["request"]
    if not isinstance(request, dict):
        raise ValueError("request must be a dict.")
    _require_fields(
        request,
        {"context_shape", "horizon", "quantiles", "frequency", "adapter_kwargs"},
        label="request",
    )
    context_shape = _shape(request["context_shape"], rank=2, label="request.context_shape")
    horizon = _positive_int(request["horizon"], label="request.horizon")
    quantiles = request["quantiles"]
    if not isinstance(quantiles, list) or not quantiles:
        raise ValueError("request.quantiles must be a non-empty list.")
    if quantiles != sorted(set(quantiles)) or any(not 0.0 < float(q) < 1.0 for q in quantiles):
        raise ValueError("request.quantiles must be sorted, unique, and in (0, 1).")
    if request["frequency"] is not None and not isinstance(request["frequency"], str):
        raise ValueError("request.frequency must be a string or null.")
    if not isinstance(request["adapter_kwargs"], dict):
        raise ValueError("request.adapter_kwargs must be a dict.")

    response = manifest["response"]
    if not isinstance(response, dict):
        raise ValueError("response must be a dict.")
    if manifest["status"] == "passed":
        _require_fields(
            response,
            {
                "point_shape",
                "quantiles_shape",
                "finite_outputs",
                "point_kind",
                "forecast_semantics",
                "metadata",
            },
            label="response",
        )
        point_shape = _shape(response["point_shape"], rank=2, label="response.point_shape")
        quantile_shape = _shape(
            response["quantiles_shape"], rank=3, label="response.quantiles_shape"
        )
        expected_point = [horizon, context_shape[1]]
        expected_quantiles = [len(quantiles), horizon, context_shape[1]]
        if point_shape != expected_point:
            raise ValueError(
                f"response.point_shape={point_shape} does not match {expected_point}."
            )
        if quantile_shape != expected_quantiles:
            raise ValueError(
                f"response.quantiles_shape={quantile_shape} does not match "
                f"{expected_quantiles}."
            )
        if response["finite_outputs"] is not True:
            raise ValueError("passed evidence requires finite_outputs=true.")
        semantics = response["forecast_semantics"]
        if not isinstance(semantics, dict):
            raise ValueError("response.forecast_semantics must be a dict.")
        _require_fields(
            semantics,
            {
                "input_layout",
                "cross_feature_semantics",
                "uncertainty_source",
                "uses_future_covariates",
            },
            label="response.forecast_semantics",
        )
        try:
            PointKind(response["point_kind"])
            InputLayout(semantics["input_layout"])
            CrossFeatureSemantics(semantics["cross_feature_semantics"])
            UncertaintySource(semantics["uncertainty_source"])
        except (TypeError, ValueError) as exc:
            raise ValueError("response semantic fields are invalid.") from exc
        if not isinstance(semantics["uses_future_covariates"], bool):
            raise ValueError(
                "response.forecast_semantics.uses_future_covariates must be bool."
            )
        if not isinstance(response["metadata"], dict):
            raise ValueError("response.metadata must be a dict.")
    elif "error" not in response:
        raise ValueError("failed evidence requires response.error.")

    checks = manifest["checks"]
    if not isinstance(checks, dict):
        raise ValueError("checks must be a dict.")
    _require_fields(checks, REQUIRED_CHECKS, label="checks")
    for name in REQUIRED_CHECKS:
        if checks[name] not in CHECK_STATUSES:
            raise ValueError(f"checks.{name} has invalid status {checks[name]!r}.")

    if manifest["status"] == "passed":
        if not manifest["model_id"]:
            raise ValueError("passed evidence requires a non-empty model_id.")
        if checks["real_package_import"] != "passed":
            raise ValueError("passed evidence requires real_package_import=passed.")
        if checks["checkpoint_smoke"] != "passed":
            raise ValueError("passed evidence requires checkpoint_smoke=passed.")

    elapsed = manifest["elapsed_seconds"]
    if isinstance(elapsed, bool) or not isinstance(elapsed, int | float) or elapsed < 0:
        raise ValueError("elapsed_seconds must be a non-negative number.")
