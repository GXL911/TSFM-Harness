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
    CORE_METADATA_KEYS,
    FAKE_HOLDOUT_BENCHMARK_NAME,
    REQUIRED_METRICS,
    REQUIRED_REFERENCE_RESULT_FIELDS,
    REQUIRED_REFERENCE_TOP_LEVEL_FIELDS,
)
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import (
    CrossFeatureSemantics,
    ForecastSemantics,
    InputLayout,
    UncertaintySource,
)


def load_reference_results(path: Path) -> dict[str, Any]:
    """Load the reference-result JSON registry and check its top-level shape."""

    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    if "results" not in payload:
        raise ValueError(f"{path} must contain a 'results' field.")

    if not isinstance(payload["results"], list):
        raise ValueError("'results' must be a list.")

    return payload


def format_float(value: float) -> str:
    """Format reference metric values with the committed six-decimal convention."""

    return f"{value:.6f}"


def make_markdown_table(results: list[dict[str, Any]]) -> str:
    """Render the reference metric table used in ``summary_fake_holdout.md``."""

    header = [
        "Model",
        "Backend",
        "Input layout",
        "Cross-feature semantics",
        "Uncertainty source",
        "Uses future covariates",
        "Environment",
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
            item.get("point_kind", "unknown"),
        ]

        lines.append("| " + " | ".join(row) + " |")

    return "\n".join(lines)


def make_semantics_notes(results: list[dict[str, Any]]) -> str:
    """Render forecast semantics notes for the summary."""

    lines = []

    for item in results:
        semantics = item["forecast_semantics"]
        notes = item.get("notes", "")
        lines.append(
            f"- `{item['model_name']}`: "
            f"input_layout=`{semantics['input_layout']}`; "
            f"cross_feature_semantics=`{semantics['cross_feature_semantics']}`; "
            f"uncertainty_source=`{semantics['uncertainty_source']}`; "
            f"uses_future_covariates=`{semantics['uses_future_covariates']}`. "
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
        "- Smallest MAE in this synthetic adapter check: "
        f"`{by_mae[0]['model_name']}` ({by_mae[0]['metrics']['mae']:.6f}).",
        "- Smallest RMSE in this synthetic adapter check: "
        f"`{by_rmse[0]['model_name']}` ({by_rmse[0]['metrics']['rmse']:.6f}).",
        "- Smallest mean pinball loss in this synthetic adapter check: "
        f"`{by_pinball[0]['model_name']}` "
        f"({by_pinball[0]['metrics']['mean_pinball_loss']:.6f}).",
        "- Closest 80% interval coverage to nominal 0.8 in this synthetic adapter check: "
        f"`{by_coverage_gap[0]['model_name']}` "
        f"({by_coverage_gap[0]['metrics']['coverage_80']:.6f}).",
        "",
        "These extrema are adapter sanity diagnostics, not model-quality rankings.",
    ]

    return "\n".join(lines)


def make_environment_table(results: list[dict[str, Any]]) -> str:
    """Render the validated environment/version matrix for reference results."""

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
    """Build a compact backend semantics table from the reference registry."""

    rows = []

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
    """Generate the canonical fake-holdout summary from the JSON registry."""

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
        "It summarizes the frozen fake-data holdout controls for non-trained "
        "classical baselines and the currently supported zero-shot TSFM adapters.",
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
        "Semantics note: baseline rows use `joint_matrix` layout, but their "
        "cross-feature semantics are `rule_independent`, not learned joint "
        "modeling. `chronos2` and `chronos2_direct` are separate Chronos-2 "
        "adapter routes, not two independent model families.",
        "",
        "## Environment matrix",
        "",
        make_environment_table(results),
        "",
        "## Forecast semantics notes",
        "",
        make_semantics_notes(results),
        "",
        "## Diagnostic extrema on frozen fake holdout",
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


def _extract_markdown_section(text: str, heading: str) -> str:
    marker = f"## {heading}"
    start = text.find(marker)
    if start < 0:
        raise ValueError(f"Markdown result file is missing section {marker!r}.")

    body_start = text.find("\n", start)
    if body_start < 0:
        return ""

    next_heading = text.find("\n## ", body_start + 1)
    if next_heading < 0:
        return text[body_start:]

    return text[body_start:next_heading]


def _extract_first_text_block(section: str) -> str:
    start_marker = "```text"
    start = section.find(start_marker)
    if start < 0:
        raise ValueError("Markdown section is missing a ```text block.")

    body_start = section.find("\n", start)
    end = section.find("```", body_start + 1)
    if body_start < 0 or end < 0:
        raise ValueError("Markdown ```text block is not closed.")

    return section[body_start + 1 : end]


def _parse_key_value_block(block: str) -> dict[str, str]:
    parsed: dict[str, str] = {}

    for raw_line in block.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if ":" in line:
            key, value = line.split(":", 1)
        elif "=" in line:
            key, value = line.split("=", 1)
        else:
            continue

        parsed[key.strip()] = value.strip()

    return parsed


def _assert_close(
    *,
    observed: float,
    expected: float,
    label: str,
    tolerance: float = 5e-6,
) -> None:
    if abs(observed - expected) > tolerance:
        raise ValueError(
            f"{label} mismatch: markdown/run value {observed} != "
            f"reference value {expected}."
        )


def _should_deep_validate_result_file(result_file: Path, repo_root: Path) -> bool:
    try:
        rel_parts = result_file.relative_to(repo_root).parts
    except ValueError:
        return False

    return len(rel_parts) >= 2 and rel_parts[0] == "results" and result_file.suffix == ".md"


def _validate_result_markdown(item: dict[str, Any], *, result_file: Path, repo_root: Path) -> None:
    """Validate frozen Markdown result files against reference JSON.

    This intentionally only applies to committed files under ``results/*.md``.
    Unit tests may point dummy payloads at README.md, and those should only
    exercise schema/path validation.
    """

    if not _should_deep_validate_result_file(result_file, repo_root):
        return

    text = result_file.read_text(encoding="utf-8")

    metrics_section = _extract_markdown_section(text, "Results")
    metrics_block = _extract_first_text_block(metrics_section)
    markdown_metrics = _parse_key_value_block(metrics_block)

    for metric_name, expected in item["metrics"].items():
        if metric_name not in markdown_metrics:
            raise ValueError(
                f"{item['result_file']} is missing metric {metric_name!r} "
                "in its ## Results block."
            )
        observed = float(markdown_metrics[metric_name])
        _assert_close(
            observed=observed,
            expected=float(expected),
            label=f"{item['result_file']}::{metric_name}",
        )

    required_literals = [
        item["model_name"],
        item["environment"],
        item.get("point_kind", ""),
    ]
    required_literals.extend(str(value) for value in item["forecast_semantics"].values())

    model_id = item.get("model_id")
    if model_id:
        required_literals.append(model_id)

    for literal in required_literals:
        if literal and literal not in text:
            raise ValueError(
                f"{item['result_file']} does not contain required reference literal "
                f"{literal!r}."
            )


def _is_runtime_version_key(key: str) -> bool:
    return key in {
        "device",
        "device_map",
        "cuda_available",
        "uses_predict_df",
        "uses_future_covariates",
    }


def _validate_env_docs_versions(item: dict[str, Any], *, repo_root: Path) -> None:
    result_file = repo_root / item.get("result_file", "")
    if not _should_deep_validate_result_file(result_file, repo_root):
        return

    env_doc = repo_root / "docs" / "envs.md"
    if not env_doc.exists():
        return

    text = env_doc.read_text(encoding="utf-8")

    environment = item["environment"]
    if environment not in text:
        raise ValueError(f"docs/envs.md does not mention environment {environment!r}.")

    for key, value in item.get("validated_versions", {}).items():
        if _is_runtime_version_key(key) or isinstance(value, bool):
            continue

        value_text = str(value)
        patterns = [
            f"{key}=={value_text}",
            f"{key}: {value_text}",
            f"{key} = {value_text}",
            f"{key}: `{value_text}`",
            f"{key} = `{value_text}`",
            value_text,
        ]
        if not any(pattern in text for pattern in patterns):
            raise ValueError(
                "docs/envs.md does not appear to document validated version "
                f"{key}={value_text!r} for model {item['model_name']!r}."
            )


def _validate_matching_run_artifacts(
    item: dict[str, Any],
    *,
    repo_root: Path,
    setup: dict[str, Any],
) -> None:
    """Validate optional ad-hoc run artifacts if they exist locally.

    ``results/runs`` is ignored by release packaging, but developers often keep
    local JSON artifacts there. When a matching artifact exists, compare it
    against the frozen reference entry so stale local runs are caught early.
    """

    runs_dir = repo_root / "results" / "runs"
    if not runs_dir.exists():
        return

    stem = (
        f"{item['model_name']}_fake_T{setup['T_full']}_F{setup['F']}_"
        f"H{setup['H']}_seed{setup['seed']}"
    )

    run_json = runs_dir / f"{stem}.json"
    if not run_json.exists():
        return

    payload = json.loads(run_json.read_text(encoding="utf-8"))

    expected_fields = {
        "model_name": item["model_name"],
        "T": setup["T_full"],
        "F": setup["F"],
        "H": setup["H"],
        "seed": setup["seed"],
        "quantiles": setup["quantiles"],
    }

    for key, expected in expected_fields.items():
        observed = payload.get(key)
        if observed != expected:
            raise ValueError(
                f"{run_json} field {key!r} mismatch: {observed!r} != {expected!r}."
            )

    scores = payload.get("scores")
    if not isinstance(scores, dict):
        raise ValueError(f"{run_json} must contain a scores dict.")

    for metric_name, expected in item["metrics"].items():
        if metric_name not in scores:
            raise ValueError(f"{run_json} is missing score {metric_name!r}.")
        _assert_close(
            observed=float(scores[metric_name]),
            expected=float(expected),
            label=f"{run_json}::{metric_name}",
        )

    metadata = payload.get("result_metadata")
    if not isinstance(metadata, dict):
        raise ValueError(f"{run_json} must contain a result_metadata dict.")

    missing_metadata = sorted(CORE_METADATA_KEYS - set(metadata))
    if missing_metadata:
        raise ValueError(
            f"{run_json} result_metadata is missing core keys: {missing_metadata}."
        )

    comparable_metadata = {
        "point_kind": item["point_kind"],
        "model_id": item.get("model_id"),
    }
    for key, expected in comparable_metadata.items():
        if expected is None:
            continue
        if metadata.get(key) != expected:
            raise ValueError(
                f"{run_json} result_metadata.{key} mismatch: "
                f"{metadata.get(key)!r} != {expected!r}."
            )

    expected_semantics = item["forecast_semantics"]
    observed_semantics = metadata.get("forecast_semantics")
    if observed_semantics != expected_semantics:
        raise ValueError(
            f"{run_json} result_metadata.forecast_semantics mismatch: "
            f"{observed_semantics!r} != {expected_semantics!r}."
        )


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
        ForecastSemantics(
            input_layout=InputLayout(raw["input_layout"]),
            cross_feature_semantics=CrossFeatureSemantics(raw["cross_feature_semantics"]),
            uncertainty_source=UncertaintySource(raw["uncertainty_source"]),
            uses_future_covariates=raw["uses_future_covariates"],
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} is not valid: {raw!r}.") from exc


def validate_reference_payload(payload: dict[str, Any], *, repo_root: Path) -> None:
    """Validate reference registry schema, result files, docs, and optional run artifacts."""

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

        try:
            PointKind(item["point_kind"])
        except ValueError as exc:
            raise ValueError(f"{label}.point_kind={item['point_kind']!r} is not valid.") from exc

        _validate_forecast_semantics(
            item["forecast_semantics"],
            label=f"{label}.forecast_semantics",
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

        _validate_result_markdown(item, result_file=result_file, repo_root=repo_root)
        _validate_env_docs_versions(item, repo_root=repo_root)
        _validate_matching_run_artifacts(item, repo_root=repo_root, setup=payload["setup"])


def validate_summary_is_current(
    *,
    payload: dict[str, Any],
    summary_path: Path,
) -> None:
    """Fail if the committed Markdown summary differs from generated content."""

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
    """Validate the reference JSON and generated Markdown summary as one contract."""

    payload = load_reference_results(reference_path)
    validate_reference_payload(payload, repo_root=repo_root)
    validate_summary_is_current(payload=payload, summary_path=summary_path)
