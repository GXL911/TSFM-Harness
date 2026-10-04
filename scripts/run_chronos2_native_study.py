"""Run/replay the bounded, pinned Chronos2 native ETTh1 study."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tsfm_lab.diagnostics.chronos2_native_ett import run_study, verify_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--output", type=Path, default=Path(".artifacts/chronos2-native-etth1"))
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--clean-environment", action="store_true")
    parser.add_argument(
        "--source-commit", help="Published commit containing the exact runtime sources."
    )
    parser.add_argument("--verify", type=Path, help="Replay saved audit; no model inference.")
    parser.add_argument("--official-fev", action="store_true")
    args = parser.parse_args()
    if args.verify:
        result = verify_study(args.verify, official=args.official_fev)
    else:
        if args.dataset is None:
            parser.error("--dataset is required when not replaying.")
        result = run_study(
            args.dataset,
            args.output,
            threads=args.threads,
            clean_environment=args.clean_environment,
            source_commit=args.source_commit,
        )
        result = {
            "summary": result["summary"],
            "verification": result["verification"],
            "expected_jobs": result["expected_jobs"],
        }
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
