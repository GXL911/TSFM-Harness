"""Two-zone ENTSO-E price admission and frozen study preparation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tsfm_lab.domains.electricity.entsoe import freeze_protocol, materialize_prices
from tsfm_lab.study import prepare_study
from tsfm_lab.study.recovery import study_lock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--verify-evidence",
        type=Path,
        help="rebuild retained XML and replay an evidence directory; no token/model",
    )
    mode.add_argument(
        "--plan", action="store_true", help="freeze protocol without downloads/models"
    )
    mode.add_argument(
        "--download", action="store_true", help="collect missing zones, admit and prepare study"
    )
    mode.add_argument(
        "--prepare", action="store_true", help="replay retained XML, admit and prepare; offline"
    )
    parser.add_argument("--collector", type=Path, help="standalone collector entsoe_data.py path")
    parser.add_argument(
        "--token-file", type=Path, help="local api_key literal assignment; never copied"
    )
    args = parser.parse_args()
    try:
        if args.verify_evidence:
            if args.output or args.collector or args.token_file:
                parser.error("--verify-evidence uses only the retained evidence directory")
            from tsfm_lab.domains.electricity.entsoe_evidence import verify_entsoe_evidence

            print(json.dumps(verify_entsoe_evidence(args.verify_evidence)))
            return
        if args.output is None:
            parser.error("--output is required for plan/download/prepare")
        with study_lock(args.output):
            freeze_protocol(args.output)
            if args.plan:
                print(
                    "DE_LU / FR: October 2025, native 15min + hourly, 140 planned cells; no download or model executed."
                )
                return
            if args.download:
                if args.collector is None:
                    parser.error(
                        "--download requires --collector (existing standalone entsoe_data.py)"
                    )
                from tsfm_lab.domains.electricity.entsoe_download import download_prices

                download_prices(
                    args.output, collector_path=args.collector, token_file=args.token_file
                )
            config = materialize_prices(args.output)
            study = args.output / "study"
            if not (study / "frozen.json").exists():
                prepare_study(config, study, data_root=args.output)
        print(f"Two zones admitted; 140 cells prepared. Run tsfm-study --execute-prepared {study}")
    except (ValueError, RuntimeError) as exc:
        parser.exit(2, str(exc) + "\n")


if __name__ == "__main__":
    main()
