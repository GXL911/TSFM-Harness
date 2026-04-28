import argparse
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from collect_results import generate_summary, load_reference_results  # noqa: E402


REQUIRED_TOP_LEVEL_FIELDS = {
    "benchmark_name",
    "setup",
    "results",
    "input_contract",
}

REQUIRED_RESULT_FIELDS = {
    "model_name",
    "display_name",
    "backend",
    "environment",
    "metrics",
    "result_file",
    "status",
}

REQUIRED_METRICS = {
    "mae",
    "rmse",
    "mean_pinball_loss",
    "coverage_80",
    "width_80",
}


def _require_fields(item: dict[str, Any], required: set[str], *, label: str) -> None:
    missing = sorted(required - set(item))

    if missing:
        raise ValueError(f"{label} is missing required fields: {missing}.")


def validate_reference_payload(payload: dict[str, Any], *, repo_root: Path) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, label="reference payload")

    if payload["benchmark_name"] != "fake_holdout":
        raise ValueError("benchmark_name must be 'fake_holdout'.")

    results = payload["results"]
    if not isinstance(results, list) or not results:
        raise ValueError("results must be a non-empty list.")

    seen_model_names: set[str] = set()

    for index, item in enumerate(results):
        label = f"results[{index}]"
        _require_fields(item, REQUIRED_RESULT_FIELDS, label=label)

        model_name = item["model_name"]
        if model_name in seen_model_names:
            raise ValueError(f"Duplicate model_name={model_name!r}.")
        seen_model_names.add(model_name)

        if item["status"] != "validated":
            raise ValueError(f"{label} status must be 'validated'.")

        metrics = item["metrics"]
        _require_fields(metrics, REQUIRED_METRICS, label=f"{label}.metrics")

        for metric_name in REQUIRED_METRICS:
            value = metrics[metric_name]
            if not isinstance(value, int | float):
                raise ValueError(f"{label}.metrics.{metric_name} must be numeric.")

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


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate reference benchmark result files.")
    parser.add_argument(
        "--reference",
        type=str,
        default="results/fake_holdout_reference.json",
        help="Path to reference results JSON.",
    )
    parser.add_argument(
        "--summary",
        type=str,
        default="results/summary_fake_holdout.md",
        help="Path to generated Markdown summary.",
    )
    args = parser.parse_args()

    repo_root = Path.cwd()

    validate_reference_results(
        reference_path=Path(args.reference),
        summary_path=Path(args.summary),
        repo_root=repo_root,
    )

    print("Reference results are valid.")


if __name__ == "__main__":
    main()
