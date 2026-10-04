"""Compare a saved single-target CSV study with the official FEV Task protocol."""

import argparse
import json
from pathlib import Path

from tsfm_lab.study.fev import compare_fev_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument(
        "--output", type=Path, help="optional JSON output outside the immutable study directory"
    )
    args = parser.parse_args()
    result = compare_fev_study(args.study)
    if args.output:
        if args.output.resolve().is_relative_to(args.study.resolve()):
            parser.error("official comparison output must be outside the immutable study directory")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "comparisons"}))


if __name__ == "__main__":
    main()
