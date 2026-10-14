"""Synthetic fake-holdout registry utilities.

The JSON registry is the only source of truth. Markdown is a deterministic view
of that JSON. This module deliberately does not parse prose documents, inspect
environment notes, or treat local run artifacts as proof of reproducibility.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tsfm_lab.core.contracts import (
    FAKE_HOLDOUT_BENCHMARK_NAME,
    REQUIRED_METRICS,
    REQUIRED_REFERENCE_RESULT_FIELDS,
    REQUIRED_REFERENCE_TOP_LEVEL_FIELDS,
    SYNTHETIC_DIAGNOSTIC_ARTIFACT_KIND,
)
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import ForecastSemantics


def load_reference_results(path: Path) -> dict[str, Any]:
    """Load a machine-readable synthetic reference registry."""

    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    if not isinstance(payload.get("results"), list):
        raise ValueError("'results' must be a list.")

    return payload


def format_float(value: float) -> str:
    """Format metric values with the committed six-decimal convention."""

    return f"{value:.6f}"


def make_markdown_table(results: list[dict[str, Any]]) -> str:
    """Render one compact synthetic-diagnostic table."""

    header = [
        "Model",
        "Backend",
        "Input layout",
        "Cross-feature semantics",
        "Uncertainty source",
        "Future covariates",
        "Environment label",
        "MAE",
        "RMSE",
        "Mean pinball",
        "Coverage 80",
        "Width 80",
        "Point kind",
    ]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * len(header)) + " |",
    ]

    for item in results:
        metrics = item["metrics"]
        semantics = item["forecast_semantics"]
        row = [
            item["display_name"],
            item["backend"],
            semantics["input_layout"],
            semantics["cross_feature_semantics"],
            semantics["uncertainty_source"],
            str(semantics["uses_future_covariates"]),
            item["environment"],
            format_float(metrics["mae"]),
            format_float(metrics["rmse"]),
            format_float(metrics["mean_pinball_loss"]),
            format_float(metrics["coverage_80"]),
            format_float(metrics["width_80"]),
            item["point_kind"],
        ]
        lines.append("| " + " | ".join(row) + " |")

    return "\n".join(lines)


def make_semantics_notes(results: list[dict[str, Any]]) -> str:
    """Render route semantics and optional interpretation notes."""

    if not results:
        return "No synthetic reference rows are registered."

    lines: list[str] = []
    for item in results:
        semantics = item["forecast_semantics"]
        suffix = f" {item['notes']}" if item.get("notes") else ""
        lines.append(
            f"- `{item['model_name']}`: "
            f"input_layout=`{semantics['input_layout']}`; "
            f"cross_feature_semantics=`{semantics['cross_feature_semantics']}`; "
            f"uncertainty_source=`{semantics['uncertainty_source']}`; "
            f"uses_future_covariates=`{semantics['uses_future_covariates']}`."
            f"{suffix}"
        )
    return "\n".join(lines)


def build_backend_mode_rows(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Build compact route-semantics rows for CLI inspection."""

    rows: list[dict[str, str]] = []
    for item in payload["results"]:
        semantics = item["forecast_semantics"]
        rows.append(
            {
                "model_name": item["model_name"],
                "display_name": item["display_name"],
                "input_layout": semantics["input_layout"],
                "cross_feature_semantics": semantics["cross_feature_semantics"],
                "uncertainty_source": semantics["uncertainty_source"],
                "uses_future_covariates": str(semantics["uses_future_covariates"]),
                "environment": item["environment"],
            }
        )
    return rows


def generate_summary(payload: dict[str, Any]) -> str:
    """Generate the sole committed Markdown view of the JSON registry."""

    setup = payload["setup"]
    lines = [
        "# Fake Holdout Synthetic Diagnostic Summary",
        "",
        "This file is generated from `results/fake_holdout_reference.json`.",
        "The JSON registry is the source of truth; this Markdown file is only a view.",
        "",
        "> These rows are synthetic adapter diagnostics, not a real-data model leaderboard",
        "> and not evidence that a backend is reproducible in a clean environment.",
        "",
        "## Input contract",
        "",
        "```text",
        payload["input_contract"],
        "```",
        "",
        "## Diagnostic setup",
        "",
        "```text",
        f"N_total = {setup['T_full']}",
        f"F = {setup['F']}",
        f"H = {setup['H']}",
        f"seed = {setup['seed']}",
        f"quantiles = {setup['quantiles']}",
        f"X_context = {setup['split']['X_context']}",
        f"Y_true = {setup['split']['Y_true']}",
        "```",
        "",
        "## Recorded synthetic metrics",
        "",
        make_markdown_table(payload["results"]),
        "",
        "Environment values above are historical labels only. Package import, checkpoint",
        "execution, and clean-environment reproduction require separate evidence manifests.",
        "",
        "## Forecast semantics notes",
        "",
        make_semantics_notes(payload["results"]),
        "",
        "## Interpretation policy",
        "",
    ]

    for item in payload.get("interpretation_policy", []):
        lines.append(f"- {item}")

    lines.append("")
    return "\n".join(lines)


def _require_fields(item: dict[str, Any], required: set[str], *, label: str) -> None:
    missing = sorted(required - set(item))
    if missing:
        raise ValueError(f"{label} is missing required fields: {missing}.")


def _validate_positive_int(value: Any, *, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{label} must be a positive integer.")
    return value


def _validate_setup(setup: Any) -> None:
    if not isinstance(setup, dict):
        raise ValueError("setup must be a dict.")

    _require_fields(
        setup,
        {"T_full", "F", "H", "seed", "quantiles", "split"},
        label="setup",
    )
    total_length = _validate_positive_int(setup["T_full"], label="setup.T_full")
    _validate_positive_int(setup["F"], label="setup.F")
    horizon = _validate_positive_int(setup["H"], label="setup.H")
    if total_length <= horizon:
        raise ValueError("setup.T_full must be greater than setup.H for holdout splitting.")

    quantiles = setup["quantiles"]
    if not isinstance(quantiles, list) or not quantiles:
        raise ValueError("setup.quantiles must be a non-empty list.")
    if any(isinstance(q, bool) or not isinstance(q, int | float) for q in quantiles):
        raise ValueError("setup.quantiles must contain numeric values.")
    if any(not 0.0 < float(q) < 1.0 for q in quantiles):
        raise ValueError("setup.quantiles must lie in (0, 1).")
    if quantiles != sorted(set(quantiles)):
        raise ValueError("setup.quantiles must be sorted and unique.")

    split = setup["split"]
    if not isinstance(split, dict):
        raise ValueError("setup.split must be a dict.")
    _require_fields(split, {"X_context", "Y_true"}, label="setup.split")


def _validate_forecast_semantics(raw: Any, *, label: str) -> None:
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be a dict.")

    required = {
        "input_layout",
        "cross_feature_semantics",
        "uncertainty_source",
        "uses_future_covariates",
    }
    _require_fields(raw, required, label=label)

    try:
        ForecastSemantics(**raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} is not valid: {raw!r}.") from exc


def _validate_metrics(metrics: Any, *, label: str) -> None:
    if not isinstance(metrics, dict):
        raise ValueError(f"{label} must be a dict.")
    _require_fields(metrics, REQUIRED_METRICS, label=label)

    for metric_name in REQUIRED_METRICS:
        value = metrics[metric_name]
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(f"{label}.{metric_name} must be numeric.")

    for metric_name in {"mae", "rmse", "mean_pinball_loss", "width_80"}:
        if metrics[metric_name] < 0:
            raise ValueError(f"{label}.{metric_name} must be non-negative.")
    if not 0.0 <= metrics["coverage_80"] <= 1.0:
        raise ValueError(f"{label}.coverage_80 must be in [0, 1].")


def validate_reference_payload(payload: dict[str, Any]) -> None:
    """Validate machine-readable facts only."""

    _require_fields(payload, REQUIRED_REFERENCE_TOP_LEVEL_FIELDS, label="reference payload")
    if payload["artifact_kind"] != SYNTHETIC_DIAGNOSTIC_ARTIFACT_KIND:
        raise ValueError(
            f"artifact_kind must be {SYNTHETIC_DIAGNOSTIC_ARTIFACT_KIND!r}."
        )
    if payload["benchmark_name"] != FAKE_HOLDOUT_BENCHMARK_NAME:
        raise ValueError(f"benchmark_name must be {FAKE_HOLDOUT_BENCHMARK_NAME!r}.")

    _validate_setup(payload["setup"])

    results = payload["results"]
    if not isinstance(results, list) or not results:
        raise ValueError("results must be a non-empty list.")

    seen_model_names: set[str] = set()
    for index, item in enumerate(results):
        label = f"results[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{label} must be a dict.")
        _require_fields(item, REQUIRED_REFERENCE_RESULT_FIELDS, label=label)

        model_name = item["model_name"]
        if not isinstance(model_name, str) or not model_name:
            raise ValueError(f"{label}.model_name must be a non-empty string.")
        if model_name in seen_model_names:
            raise ValueError(f"Duplicate model_name={model_name!r}.")
        seen_model_names.add(model_name)

        try:
            PointKind(item["point_kind"])
        except ValueError as exc:
            raise ValueError(f"{label}.point_kind={item['point_kind']!r} is not valid.") from exc

        _validate_forecast_semantics(
            item["forecast_semantics"], label=f"{label}.forecast_semantics"
        )
        _validate_metrics(item["metrics"], label=f"{label}.metrics")


def validate_summary_is_current(*, payload: dict[str, Any], summary_path: Path) -> None:
    """Fail when the committed generated view differs from the JSON registry."""

    if not summary_path.exists():
        raise ValueError(f"Summary file does not exist: {summary_path}.")
    expected = generate_summary(payload)
    current = summary_path.read_text(encoding="utf-8")
    if current != expected:
        raise ValueError(
            f"{summary_path} is out of date. "
            "Run `python scripts/collect_results.py` and commit the regenerated summary."
        )


def validate_reference_results(*, reference_path: Path, summary_path: Path) -> None:
    """Validate the JSON source of truth and its generated Markdown view."""

    payload = load_reference_results(reference_path)
    validate_reference_payload(payload)
    validate_summary_is_current(payload=payload, summary_path=summary_path)
