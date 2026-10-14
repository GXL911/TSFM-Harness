import argparse
from pathlib import Path

from tsfm_lab.diagnostics.fake_holdout import generate_summary, load_reference_results


def main() -> None:
    """Generate the committed fake-holdout Markdown summary."""

    parser = argparse.ArgumentParser(
        description="Generate fake-holdout diagnostic summary from reference JSON."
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
