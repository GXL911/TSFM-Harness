import argparse
import json
from pathlib import Path
from typing import Any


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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate fake-holdout benchmark summary from reference JSON."
    )
    parser.add_argument(
        "--input",
        type=str,
        default="results/fake_holdout_reference.json",
        help="Path to reference results JSON.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="results/summary_fake_holdout.md",
        help="Path to generated Markdown summary.",
    )

    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)

    payload = load_reference_results(input_path)
    summary = generate_summary(payload)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(summary, encoding="utf-8")

    print(f"Wrote summary to: {output_path}")


if __name__ == "__main__":
    main()
