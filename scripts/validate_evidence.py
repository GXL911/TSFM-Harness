"""Validate committed backend verification manifests."""

from __future__ import annotations

import argparse
from pathlib import Path

from tsfm_lab.verification import load_backend_smoke_manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate accepted backend verification JSON files."
    )
    parser.add_argument("--directory", type=Path, default=Path("evidence/accepted"))
    args = parser.parse_args()

    manifests = sorted(args.directory.glob("*.json"))
    for path in manifests:
        load_backend_smoke_manifest(path)
        print(f"valid: {path}")

    if not manifests:
        print("No accepted backend verification manifests are committed yet.")
    else:
        print(f"Validated {len(manifests)} backend verification manifest(s).")


if __name__ == "__main__":
    main()
