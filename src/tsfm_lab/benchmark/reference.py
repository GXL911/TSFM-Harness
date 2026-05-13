"""Reference fake-holdout registry utilities.

This module is intentionally backend-free. It owns the machine-checkable
reference-result schema and summary generation used by the thin CLI wrappers in
``scripts/``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tsfm_lab.core.contracts import (
    FAKE_HOLDOUT_BENCHMARK_NAME,
    REQUIRED_CAPABILITY_FIELDS,
    REQUIRED_METRICS,
    REQUIRED_REFERENCE_RESULT_FIELDS,
    REQUIRED_REFERENCE_TOP_LEVEL_FIELDS,
    VALID_ADAPTER_INPUT_MODES,
)


def load_reference_results(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    if "results" not in payload:
        raise ValueError(f"{path} must contain a 'results' field.")

    if not isinstance(payload["results"], list):
        raise ValueError("'results' must be a list.")

    return payload


def format_float(value: float) -> str:
    return f"{value:.6f}"


def make_markdown_table(results: list[dict[str, Any]]) -> str:
    header = [
        "Model",
        "Backend",
        "Adapter input mode",
        "Family native MV",
        "Environment",
        "MAE",
        "RMSE",
        "Mean pinball",
        "Coverage 80",
        "Width 80",
    ]

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * len(header)) + " |",
    ]

    for item in results:
        metrics = item["metrics"]
        capabilities = item.get("model_family_capabilities", {})

        row = [
            item["display_name"],
            item["backend"],
            item["adapter_input_mode"],
            capabilities.get("native_multivariate", "unknown"),
            item["environment"],
            format_float(metrics["mae"]),
            format_float(metrics["rmse"]),
            format_float(metrics["mean_pinball_loss"]),
            format_float(metrics["coverage_80"]),
            format_float(metrics["width_80"]),
        ]

        lines.append("| " + " | ".join(row) + " |")

    return "\n".join(lines)


def make_capability_notes(results: list[dict[str, Any]]) -> str:
    lines = []

    for item in results:
        capabilities = item.get("model_family_capabilities", {})
        notes = capabilities.get("notes", "")
        lines.append(
            f"- `{item['model_name']}`: "
            f"adapter_input_mode=`{item['adapter_input_mode']}`; "
            f"family_native_multivariate=`{capabilities.get('native_multivariate', 'unknown')}`; "
            f"covariates=`{capabilities.get('covariates', 'unknown')}`; "
            f"probabilistic=`{capabilities.get('probabilistic', 'unknown')}`. "
            f"{notes}"
        )

    if not lines:
        return "No reference results are registered."

    return "\n".join(lines)


def make_ranked_notes(results: list[dict[str, Any]]) -> str:
    """
    Produce cautious diagnostic notes.

    These are not model-quality claims because the benchmark uses fake data.
    """
    if not results:
        return "No reference results are registered."

    by_mae = sorted(results, key=lambda x: x["metrics"]["mae"])
    by_rmse = sorted(results, key=lambda x: x["metrics"]["rmse"])
    by_pinball = sorted(results, key=lambda x: x["metrics"]["mean_pinball_loss"])
    by_coverage_gap = sorted(
        results,
        key=lambda x: abs(x["metrics"]["coverage_80"] - 0.8),
    )

    lines = [
        "- Lowest MAE on this fake holdout run: "
        f"`{by_mae[0]['model_name']}` ({by_mae[0]['metrics']['mae']:.6f}).",
        "- Lowest RMSE on this fake holdout run: "
        f"`{by_rmse[0]['model_name']}` ({by_rmse[0]['metrics']['rmse']:.6f}).",
        "- Lowest mean pinball loss on this fake holdout run: "
        f"`{by_pinball[0]['model_name']}` "
        f"({by_pinball[0]['metrics']['mean_pinball_loss']:.6f}).",
        "- Closest 80% interval coverage to nominal 0.8: "
        f"`{by_coverage_gap[0]['model_name']}` "
        f"({by_coverage_gap[0]['metrics']['coverage_80']:.6f}).",
        "",
        "These notes are adapter sanity diagnostics, not a general model ranking.",
    ]

    return "\n".join(lines)


def make_environment_table(results: list[dict[str, Any]]) -> str:
    lines = [
        "| Model | Environment | Validated versions |",
        "|---|---|---|",
    ]

    for item in results:
        versions = ", ".join(
            f"`{name}=={version}`"
            for name, version in item.get("validated_versions", {}).items()
        )

        lines.append(f"| {item['display_name']} | `{item['environment']}` | {versions} |")

    return "\n".join(lines)


def build_backend_mode_rows(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Build a compact backend-mode table from the reference registry."""

    rows = []

    for item in payload["results"]:
        capabilities = item.get("model_family_capabilities", {})
        rows.append(
            {
                "model_name": item["model_name"],
                "display_name": item["display_name"],
                "adapter_input_mode": item["adapter_input_mode"],
                "family_native_multivariate": capabilities.get(
                    "native_multivariate",
                    "unknown",
                ),
                "environment": item["environment"],
            }
        )

    return rows


def generate_summary(payload: dict[str, Any]) -> str:
    setup = payload["setup"]
    results = payload["results"]

    lines = [
        "# Fake Holdout Reference Summary",
        "",
        "## Status",
        "",
        "This file is generated from:",
        "",
        "```text",
        "results/fake_holdout_reference.json",
        "```",
        "",
        "It summarizes the frozen fake-data holdout baselines for the currently supported "
        "zero-shot forecasting backends.",
        "",
        "## Input contract",
        "",
        "```text",
        payload["input_contract"],
        "```",
        "",
        "## Benchmark setup",
        "",
        "```text",
        f"T_full = {setup['T_full']}",
        f"F = {setup['F']}",
        f"H = {setup['H']}",
        f"seed = {setup['seed']}",
        f"quantiles = {setup['quantiles']}",
        f"X_context = {setup['split']['X_context']}",
        f"Y_true = {setup['split']['Y_true']}",
        "```",
        "",
        "## Reference metrics",
        "",
        make_markdown_table(results),
        "",
        "## Environment matrix",
        "",
        make_environment_table(results),
        "",
        "## Adapter mode and model-family capability notes",
        "",
        make_capability_notes(results),
        "",
        "## Diagnostic notes",
        "",
        make_ranked_notes(results),
        "",
        "## Interpretation policy",
        "",
    ]

    for item in payload.get("interpretation_policy", []):
        lines.append(f"- {item}")

    lines.extend(
        [
            "",
            "## Source result files",
            "",
        ]
    )

    for item in results:
        lines.append(f"- `{item['model_name']}`: `{item['result_file']}`")

    lines.append("")

    return "\n".join(lines)


def _require_fields(item: dict[str, Any], required: set[str], *, label: str) -> None:
    missing = sorted(required - set(item))

    if missing:
        raise ValueError(f"{label} is missing required fields: {missing}.")


def validate_reference_payload(payload: dict[str, Any], *, repo_root: Path) -> None:
    _require_fields(payload, REQUIRED_REFERENCE_TOP_LEVEL_FIELDS, label="reference payload")

    if payload["benchmark_name"] != FAKE_HOLDOUT_BENCHMARK_NAME:
        raise ValueError(f"benchmark_name must be {FAKE_HOLDOUT_BENCHMARK_NAME!r}.")

    results = payload["results"]
    if not isinstance(results, list) or not results:
        raise ValueError("results must be a non-empty list.")

    seen_model_names: set[str] = set()

    for index, item in enumerate(results):
        label = f"results[{index}]"
        _require_fields(item, REQUIRED_REFERENCE_RESULT_FIELDS, label=label)

        model_name = item["model_name"]
        if model_name in seen_model_names:
            raise ValueError(f"Duplicate model_name={model_name!r}.")
        seen_model_names.add(model_name)

        if item["status"] != "validated":
            raise ValueError(f"{label} status must be 'validated'.")

        adapter_input_mode = item["adapter_input_mode"]
        if adapter_input_mode not in VALID_ADAPTER_INPUT_MODES:
            raise ValueError(
                f"{label}.adapter_input_mode={adapter_input_mode!r} is not valid. "
                f"Valid adapter input modes: {sorted(VALID_ADAPTER_INPUT_MODES)}."
            )

        capabilities = item["model_family_capabilities"]
        _require_fields(
            capabilities,
            REQUIRED_CAPABILITY_FIELDS,
            label=f"{label}.model_family_capabilities",
        )

        uses = capabilities["current_adapter_uses_family_capability"]
        if not isinstance(uses, dict):
            raise ValueError(
                f"{label}.model_family_capabilities."
                "current_adapter_uses_family_capability must be a dict."
            )

        for key in ["native_multivariate", "covariates"]:
            if key not in uses:
                raise ValueError(
                    f"{label}.model_family_capabilities."
                    f"current_adapter_uses_family_capability missing {key!r}."
                )
            if not isinstance(uses[key], bool):
                raise ValueError(
                    f"{label}.model_family_capabilities."
                    f"current_adapter_uses_family_capability.{key} must be bool."
                )

        metrics = item["metrics"]
        _require_fields(metrics, REQUIRED_METRICS, label=f"{label}.metrics")

        for metric_name in REQUIRED_METRICS:
            value = metrics[metric_name]
            if not isinstance(value, int | float):
                raise ValueError(f"{label}.metrics.{metric_name} must be numeric.")

        if metrics["mae"] < 0:
            raise ValueError(f"{label}.metrics.mae must be non-negative.")
        if metrics["rmse"] < 0:
            raise ValueError(f"{label}.metrics.rmse must be non-negative.")
        if metrics["mean_pinball_loss"] < 0:
            raise ValueError(f"{label}.metrics.mean_pinball_loss must be non-negative.")
        if not 0.0 <= metrics["coverage_80"] <= 1.0:
            raise ValueError(f"{label}.metrics.coverage_80 must be in [0, 1].")
        if metrics["width_80"] < 0:
            raise ValueError(f"{label}.metrics.width_80 must be non-negative.")

        result_file = repo_root / item["result_file"]
        if not result_file.exists():
            raise ValueError(f"{label}.result_file does not exist: {item['result_file']}.")


def validate_summary_is_current(
    *,
    payload: dict[str, Any],
    summary_path: Path,
) -> None:
    expected = generate_summary(payload)

    if not summary_path.exists():
        raise ValueError(f"Summary file does not exist: {summary_path}.")

    current = summary_path.read_text(encoding="utf-8")

    if current != expected:
        raise ValueError(
            f"{summary_path} is out of date. "
            "Run `python scripts/collect_results.py` and commit the regenerated summary."
        )


def validate_reference_results(
    *,
    reference_path: Path,
    summary_path: Path,
    repo_root: Path,
) -> None:
    payload = load_reference_results(reference_path)
    validate_reference_payload(payload, repo_root=repo_root)
    validate_summary_is_current(payload=payload, summary_path=summary_path)
