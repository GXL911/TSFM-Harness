import argparse
from pathlib import Path

from tsfm_lab.diagnostics.fake_holdout import validate_reference_results


def main() -> None:
    """Validate the synthetic diagnostic JSON and generated Markdown view."""

    parser = argparse.ArgumentParser(description="Validate synthetic diagnostic artifacts.")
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
    print("Synthetic diagnostic artifacts are valid.")


if __name__ == "__main__":
    main()
