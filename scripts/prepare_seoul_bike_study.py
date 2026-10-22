"""Admit pinned UCI Seoul bytes and freeze pilot + formal before inference."""

import argparse
import json
from pathlib import Path

from tsfm_lab.diagnostics.seoul_bike_study import prepare_seoul_studies


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare_seoul_studies(args.csv, args.output)))


if __name__ == "__main__":
    main()
