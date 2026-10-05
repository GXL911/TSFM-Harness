"""Prepare, execute or replay the configurable CSV research workflow."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tsfm_lab.study import prepare_study, run_study, verify_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--config", type=Path, help="JSON config; prepare then run by default")
    mode.add_argument("--execute-prepared", type=Path, help="execute a previously frozen directory")
    mode.add_argument(
        "--verify", type=Path, help="recompile inputs and re-score saved forecasts; no model"
    )
    parser.add_argument("--output", type=Path, help="empty destination for --config")
    parser.add_argument(
        "--data-root", type=Path, help="resolve configured CSV paths under this directory"
    )
    parser.add_argument(
        "--prepare-only", action="store_true", help="freeze the entire study before inference"
    )
    parser.add_argument(
        "--threads", type=int, help="requested torch CPU thread count, if torch is installed"
    )
    parser.add_argument("--source-commit", help="published source commit used for this run")
    parser.add_argument(
        "--verify-source",
        action="store_true",
        help="require executing source hashes to match current source",
    )
    args = parser.parse_args()
    if args.verify:
        result = verify_study(args.verify, verify_source=args.verify_source)
    else:
        if args.config:
            if args.output is None:
                parser.error("--config requires --output")
            result = prepare_study(args.config, args.output, data_root=args.data_root)
            if args.prepare_only:
                print(
                    json.dumps(
                        {
                            "frozen_fingerprint": result["fingerprint"],
                            "expected_cells": result["compiled"]["expected_cells"],
                        }
                    )
                )
                return
            output = args.output
        else:
            if args.prepare_only or args.output or args.data_root:
                parser.error("--prepare-only, --output and --data-root belong to --config")
            output = args.execute_prepared
        result = run_study(
            output,
            threads=args.threads,
            source_commit=args.source_commit,
            progress=lambda message: print(message, flush=True),
        )
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("frozen_fingerprint", "expected_cells", "status_counts", "run_statuses")
            }
        )
    )
    if (
        result["failures"]
        or any(r["status"] != "accepted" for r in result["metric_completeness"].values())
        or any(p["checks"]["status"] != "passed" for p in result.get("mechanism_probes", []))
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
