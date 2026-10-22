from __future__ import annotations

import argparse
import json
from pathlib import Path

from tsfm_lab.domains.electricity.benchmark_protocol import (
    benchmark_protocol_from_payload,
    build_de_lu_benchmark_protocol,
)
from tsfm_lab.domains.electricity.freeze import (
    electricity_dataset_freeze_manifest_from_payload,
)

_ROOT = Path(__file__).resolve().parents[1]
_MANIFEST_ROOT = _ROOT / "data_manifests" / "electricity" / "de_lu"
_DEFAULT_FREEZE = _MANIFEST_ROOT / "dataset_freeze_v1.json"
_DEFAULT_OUTPUT = _MANIFEST_ROOT / "benchmark_protocol_v1.json"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Regenerate or verify the A7 DE-LU rolling-origin benchmark protocol."
    )
    parser.add_argument("--freeze-manifest", type=Path, default=_DEFAULT_FREEZE)
    parser.add_argument("--output", type=Path, default=_DEFAULT_OUTPUT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    return parser


def main() -> int:
    args = _parser().parse_args()
    freeze_payload = json.loads(args.freeze_manifest.read_text(encoding="utf-8"))
    freeze = electricity_dataset_freeze_manifest_from_payload(freeze_payload)
    protocol = build_de_lu_benchmark_protocol(freeze)
    payload = protocol.to_dict()
    rendered = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        committed_payload = json.loads(args.output.read_text(encoding="utf-8"))
        committed = benchmark_protocol_from_payload(committed_payload, freeze=freeze)
        if committed.to_dict() != payload:
            raise SystemExit("regenerated A7 benchmark protocol does not match committed manifest")
        print(f"OK {protocol.protocol_id}")
        return 0
    if args.write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"WROTE {args.output} {protocol.protocol_id}")
        return 0
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
