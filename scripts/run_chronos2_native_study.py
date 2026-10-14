"""Replay historical v1 ETT audits. New runs use tsfm-study and a JSON configuration."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tsfm_lab.diagnostics.chronos2_native_ett import verify_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify", type=Path, required=True, help="Replay saved audit; no model inference."
    )
    parser.add_argument("--official-fev", action="store_true")
    args = parser.parse_args()
    result = verify_study(args.verify, official=args.official_fev)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
