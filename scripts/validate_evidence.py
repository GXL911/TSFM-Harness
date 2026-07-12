"""Validate committed real-backend evidence manifests."""

from __future__ import annotations

import argparse
from pathlib import Path

from tsfm_lab.evidence import load_evidence_manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate accepted evidence JSON files.")
    parser.add_argument("--directory", type=Path, default=Path("evidence/accepted"))
    args = parser.parse_args()

    manifests = sorted(args.directory.glob("*.json"))
    for path in manifests:
        load_evidence_manifest(path)
        print(f"valid: {path}")

    if not manifests:
        print("No accepted real-backend evidence manifests are committed yet.")
    else:
        print(f"Validated {len(manifests)} accepted evidence manifest(s).")


if __name__ == "__main__":
    main()
