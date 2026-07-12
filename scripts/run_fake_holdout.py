import argparse
import json
from pathlib import Path
from typing import Any

from tsfm_lab import forecast_zero_shot, make_fake_X
from tsfm_lab.evaluation.metrics import evaluate_forecast
from tsfm_lab.evaluation.split import split_single_holdout


def parse_quantiles(raw: str) -> list[float]:
    """Parse comma-separated quantile levels from the CLI."""

    return [float(x.strip()) for x in raw.split(",") if x.strip()]


def write_markdown_report(
    output_path: Path,
    *,
    model_name: str,
    T: int,
    F: int,
    H: int,
    seed: int,
    quantiles: list[float],
    scores: dict[str, float],
    result_metadata: dict[str, Any],
) -> None:
    """Write a human-readable run artifact matching the JSON scores/metadata."""

    backend = result_metadata.get("backend", "unknown")
    model_id = result_metadata.get("model_id", "unknown")
    input_contract = result_metadata.get("input_contract", "unknown")
    model_family = result_metadata.get("model_family", "unknown")
    adapter_variant = result_metadata.get("current_adapter_variant", "unknown")
    point_kind = result_metadata.get("point_kind", "unknown")
    semantics = result_metadata.get("forecast_semantics", {})
    input_layout = semantics.get("input_layout", "unknown")
    cross_feature_semantics = semantics.get("cross_feature_semantics", "unknown")
    uncertainty_source = semantics.get("uncertainty_source", "unknown")
    uses_future_covariates = semantics.get("uses_future_covariates", "unknown")
    training_mode = result_metadata.get("training_mode")

    lines = [
        f"# {model_name} Fake Holdout Run",
        "",
        "## Setup",
        "",
        "```text",
        f"T_full = {T}",
        f"F = {F}",
        f"H = {H}",
        f"seed = {seed}",
        f"quantiles = {quantiles}",
        "```",
        "",
        "## Results",
        "",
        "```text",
    ]

    for key, value in scores.items():
        lines.append(f"{key}: {value:.6f}")

    lines.extend(
        [
            "```",
            "",
            "## Adapter metadata",
            "",
            "```text",
            f"backend = {backend}",
            f"model_id = {model_id}",
            f"model_family = {model_family}",
            f"current_adapter_variant = {adapter_variant}",
            f"input_contract = {input_contract}",
            f"input_layout = {input_layout}",
            f"cross_feature_semantics = {cross_feature_semantics}",
            f"uncertainty_source = {uncertainty_source}",
            f"uses_future_covariates = {uses_future_covariates}",
            f"point_kind = {point_kind}",
            *([f"training_mode = {training_mode}"] if training_mode is not None else []),
            "```",
            "",
            "The public input shape is always `X: [T, F]`; forecast semantics record "
            "how this backend interprets that matrix.",
            "",
        ]
    )

    output_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    """Run one fake-holdout evaluation and write JSON plus Markdown artifacts."""

    parser = argparse.ArgumentParser(
        description="Run fake-data holdout evaluation for zero-shot TS foundation models."
    )

    parser.add_argument("--model", default="last_value", help="Model name registered in tsfm_lab.")
    parser.add_argument("--T", type=int, default=600, help="Total fake sequence length.")
    parser.add_argument("--F", type=int, default=6, help="Number of features.")
    parser.add_argument("--H", type=int, default=48, help="Forecast horizon.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for fake data.")
    parser.add_argument(
        "--quantiles",
        type=str,
        default="0.1,0.5,0.9",
        help="Comma-separated quantile levels, e.g. 0.1,0.5,0.9.",
    )
    parser.add_argument(
        "--frequency",
        type=str,
        default=None,
        help="Explicit pandas-compatible frequency required by chronos2 and moirai2.",
    )
    parser.add_argument(
        "--toto2-context-alignment-policy",
        choices=["strict", "trim_left"],
        default="strict",
        help="Toto2 patch alignment policy; trimming must be explicitly requested.",
    )
    parser.add_argument(
        "--outdir",
        type=str,
        default="results/runs",
        help="Directory for JSON and Markdown outputs.",
    )

    args = parser.parse_args()

    quantiles = parse_quantiles(args.quantiles)

    X_full = make_fake_X(T=args.T, F=args.F, seed=args.seed)
    X_context, y_true = split_single_holdout(X_full, pred_len=args.H)

    forecaster_kwargs: dict[str, Any] = {}
    if args.model in {"chronos2", "moirai2"}:
        forecaster_kwargs["freq"] = args.frequency
    if args.model == "toto2":
        forecaster_kwargs["context_alignment_policy"] = (
            args.toto2_context_alignment_policy
        )

    result = forecast_zero_shot(
        X=X_context,
        pred_len=args.H,
        quantiles=quantiles,
        model_name=args.model,
        **forecaster_kwargs,
    )

    scores = evaluate_forecast(y_true, result)
    result_report_metadata = {
        **result.metadata,
        "point_kind": result.point_kind.value,
        "forecast_semantics": {
            "input_layout": result.semantics.input_layout.value,
            "cross_feature_semantics": result.semantics.cross_feature_semantics.value,
            "uncertainty_source": result.semantics.uncertainty_source.value,
            "uses_future_covariates": result.semantics.uses_future_covariates,
        },
    }

    print("scores:")
    for key, value in scores.items():
        print(f"  {key}: {value:.6f}")

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    stem = f"{args.model}_fake_T{args.T}_F{args.F}_H{args.H}_seed{args.seed}"

    json_path = outdir / f"{stem}.json"
    md_path = outdir / f"{stem}.md"

    payload = {
        "model_name": args.model,
        "T": args.T,
        "F": args.F,
        "H": args.H,
        "seed": args.seed,
        "quantiles": quantiles,
        "scores": scores,
        "result_metadata": result_report_metadata,
    }

    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    write_markdown_report(
        md_path,
        model_name=args.model,
        T=args.T,
        F=args.F,
        H=args.H,
        seed=args.seed,
        quantiles=quantiles,
        scores=scores,
        result_metadata=result_report_metadata,
    )

    print(f"\nSaved JSON report to: {json_path}")
    print(f"Saved Markdown report to: {md_path}")


if __name__ == "__main__":
    main()
