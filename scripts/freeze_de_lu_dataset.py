from __future__ import annotations

import argparse
import json
from pathlib import Path

from tsfm_lab.domains.electricity import (
    freeze_smard_day_ahead_price_dataset,
    information_contracts_from_payload,
    source_ledger_from_payload,
)

_ROOT = Path(__file__).resolve().parents[1]
_MANIFEST_ROOT = _ROOT / "data_manifests" / "electricity" / "de_lu"
_DEFAULT_OUTPUT = _MANIFEST_ROOT / "dataset_freeze_v1.json"
_TARGET_ASSET_ID = "smard_de_lu_day_ahead_price"


def _load_contracts():
    source_payload = json.loads((_MANIFEST_ROOT / "sources.json").read_text(encoding="utf-8"))
    information_payload = json.loads(
        (_MANIFEST_ROOT / "information_contracts.json").read_text(encoding="utf-8")
    )
    sources = source_ledger_from_payload(source_payload)
    contracts = information_contracts_from_payload(information_payload)
    source = next(item for item in sources if item.asset_id == _TARGET_ASSET_ID)
    return contracts, source


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Regenerate or verify the V1 DE-LU day-ahead-price dataset freeze "
            "from official SMARD exports."
        )
    )
    parser.add_argument("raw_paths", nargs="+", type=Path, help="Official SMARD CSV exports.")
    parser.add_argument("--start", default="2024-01-01", help="First complete delivery day.")
    parser.add_argument("--end", default="2026-08-30", help="Last complete delivery day.")
    parser.add_argument(
        "--output",
        type=Path,
        default=_DEFAULT_OUTPUT,
        help="Freeze manifest path used by --write or --check.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--write",
        action="store_true",
        help="Write the regenerated freeze manifest to --output.",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="Fail unless the regenerated manifest exactly matches --output.",
    )
    return parser


def main() -> int:
    args = _parser().parse_args()
    contracts, source = _load_contracts()
    bundle = freeze_smard_day_ahead_price_dataset(
        tuple(args.raw_paths),
        source_asset=source,
        information_contracts=contracts,
        start_delivery_day=args.start,
        end_delivery_day=args.end,
    )
    payload = bundle.manifest.to_dict()
    rendered = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        if not args.output.is_file():
            raise FileNotFoundError(f"committed freeze manifest does not exist: {args.output}")
        committed = json.loads(args.output.read_text(encoding="utf-8"))
        if committed != payload:
            raise SystemExit(
                "regenerated DE-LU dataset freeze does not match the committed manifest"
            )
        print(f"OK {bundle.manifest.freeze_id}")
        return 0

    if args.write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"WROTE {args.output} {bundle.manifest.freeze_id}")
        return 0

    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
