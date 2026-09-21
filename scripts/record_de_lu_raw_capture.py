from __future__ import annotations

import argparse
import json
from pathlib import Path

from tsfm_lab._internal.canonical import canonical_json
from tsfm_lab.domains.electricity.capture import record_raw_capture
from tsfm_lab.domains.electricity.source import source_ledger_from_payload


def _load_source_asset(repo_root: Path, asset_id: str):
    ledger_path = (
        repo_root
        / "data_manifests"
        / "electricity"
        / "de_lu"
        / "sources.json"
    )
    payload = json.loads(ledger_path.read_text(encoding="utf-8"))
    assets = source_ledger_from_payload(payload)
    by_id = {asset.asset_id: asset for asset in assets}
    try:
        return by_id[asset_id]
    except KeyError as exc:
        raise SystemExit(f"unknown DE-LU source asset_id: {asset_id}") from exc


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Record provenance for one already-acquired DE-LU raw source file. "
            "This script does not download data."
        )
    )
    parser.add_argument("raw_file", type=Path)
    parser.add_argument("--asset-id", required=True)
    parser.add_argument("--captured-at-utc", required=True)
    parser.add_argument("--start-day", required=True)
    parser.add_argument("--end-day", required=True)
    parser.add_argument("--source-reference", required=True)
    parser.add_argument("--observed-coverage-start")
    parser.add_argument("--observed-coverage-end")
    parser.add_argument("--observed-resolution")
    parser.add_argument("--acquisition-method", default="official_export")
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional JSON output path. Without it, the canonical record is printed.",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    source_asset = _load_source_asset(repo_root, args.asset_id)
    record = record_raw_capture(
        args.raw_file,
        source_asset=source_asset,
        captured_at_utc=args.captured_at_utc,
        requested_start_delivery_day=args.start_day,
        requested_end_delivery_day=args.end_day,
        source_reference=args.source_reference,
        observed_coverage_start=args.observed_coverage_start,
        observed_coverage_end=args.observed_coverage_end,
        observed_resolution=args.observed_resolution,
        acquisition_method=args.acquisition_method,
    )
    rendered = canonical_json(record.to_dict()) + "\n"

    if args.output is None:
        print(rendered, end="")
        return

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"wrote {args.output} ({record.capture_id})")


if __name__ == "__main__":
    main()
