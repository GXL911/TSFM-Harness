import argparse
from pathlib import Path

from tsfm_lab.benchmark.reference import validate_reference_results


def main() -> None:
    """CLI wrapper for validating reference JSON, result files, and summary."""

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

    validate_reference_results(
        reference_path=Path(args.reference),
        summary_path=Path(args.summary),
        repo_root=Path.cwd(),
    )

    print("Reference results are valid.")


if __name__ == "__main__":
    main()
