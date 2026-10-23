"""Prepare, execute or replay the configurable CSV research workflow."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tsfm_lab.study import prepare_study, resume_study, run_study, verify_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--config", type=Path, help="JSON config; prepare then run by default")
    mode.add_argument(
        "--resume", type=Path, help="continue missing work in an interrupted directory"
    )
    mode.add_argument("--execute-prepared", type=Path, help="execute a previously frozen directory")
    mode.add_argument(
        "--verify", type=Path, help="recompile inputs and re-score saved forecasts; no model"
    )
    mode.add_argument(
        "--explain", type=Path, help="explain a config and route rejections; no model"
    )
    mode.add_argument("--inspect", type=Path, help="verify and display saved predictions/failures")
    mode.add_argument(
        "--demo", action="store_true", help="create and run a complete synthetic example"
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="view format for --explain/--inspect",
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
    parser.add_argument(
        "--record-source",
        action="store_true",
        help="optionally record per-file source hashes for --verify-source",
    )
    parser.add_argument("--source-commit", help="published source commit used for this run")
    parser.add_argument(
        "--verify-source",
        action="store_true",
        help="require executing source hashes to match current source",
    )
    args = parser.parse_args()
    if args.explain or args.inspect:
        if (
            args.output
            or args.prepare_only
            or args.threads
            or args.source_commit
            or args.record_source
        ):
            parser.error("view commands do not execute or prepare; omit execution/output options")
        if args.inspect and args.data_root:
            parser.error("--inspect uses retained inputs, not --data-root")
        from tsfm_lab.study.inspection import (
            explain_config,
            inspect_study,
            render_plan,
            render_results,
        )

        view = (
            explain_config(args.explain, data_root=args.data_root)
            if args.explain
            else inspect_study(args.inspect, verify_source=args.verify_source)
        )
        print(
            json.dumps(view, indent=2)
            if args.format == "json"
            else (render_plan(view) if args.explain else render_results(view))
        )
        return
    if args.demo:
        if args.output is None:
            parser.error("--demo requires --output for the editable example directory")
        if args.data_root:
            parser.error("--demo generates its own data; omit --data-root")
        from tsfm_lab.study.demo import create_demo

        args.config, args.output = create_demo(args.output)
    if args.verify:
        result = verify_study(args.verify, verify_source=args.verify_source)
    else:
        if args.config:
            if args.output is None:
                parser.error("--config requires --output")
            result = prepare_study(args.config, args.output, data_root=args.data_root)
            if args.prepare_only:
                from tsfm_lab.study.frozen import load_frozen
                from tsfm_lab.study.inspection import describe_plan, render_plan

                print(render_plan(describe_plan(load_frozen(args.output)[1])))
                print(
                    json.dumps(
                        {
                            "expected_cells": result["compiled"]["expected_cells"],
                        }
                    )
                )
                return
            output = args.output
        else:
            if args.prepare_only or args.output or args.data_root:
                parser.error("--prepare-only, --output and --data-root belong to --config")
            output = args.execute_prepared or args.resume
        if args.resume and args.record_source:
            parser.error("--record-source belongs to a new run")
        execute = resume_study if args.resume else run_study
        options = {} if args.resume else {"record_source": args.record_source}
        result = execute(
            output,
            **options,
            threads=args.threads,
            source_commit=args.source_commit,
            progress=lambda message: print(message, flush=True),
        )
    print(json.dumps({k: result[k] for k in ("expected_cells", "status_counts", "run_statuses")}))
    if (
        result["failures"]
        or any(r["status"] != "accepted" for r in result["metric_completeness"].values())
        or any(p["checks"]["status"] != "passed" for p in result.get("mechanism_probes", []))
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
