import argparse
from pathlib import Path

from tsfm_lab.benchmark.reference import validate_reference_results


def main() -> None:
    """Validate the synthetic reference JSON and generated Markdown view."""

    parser = argparse.ArgumentParser(description="Validate synthetic reference artifacts.")
    parser.add_argument(
        "--reference",
        default="results/fake_holdout_reference.json",
        help="Path to the machine-readable reference JSON.",
    )
    parser.add_argument(
        "--summary",
        default="results/summary_fake_holdout.md",
        help="Path to the generated Markdown summary.",
    )
    args = parser.parse_args()

    validate_reference_results(
        reference_path=Path(args.reference),
        summary_path=Path(args.summary),
    )
    print("Synthetic reference artifacts are valid.")


if __name__ == "__main__":
    main()
