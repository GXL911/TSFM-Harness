"""Recompile inputs, replay durable events and re-score a saved study archive."""

import argparse
import json
from pathlib import Path

from tsfm_lab.study.bundle import verify_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--verify-source", action="store_true")
    parser.add_argument("--official-fev", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            verify_bundle(
                args.bundle, verify_source=args.verify_source, official_fev=args.official_fev
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
