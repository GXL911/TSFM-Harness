"""Validate committed electricity research-data evidence identities."""

from __future__ import annotations

import json
from pathlib import Path

from tsfm_lab.diagnostics.electricity_real_smoke import real_data_smoke_evidence_from_payload
from tsfm_lab.domains.electricity import electricity_dataset_freeze_manifest_from_payload

_ROOT = Path(__file__).resolve().parents[1]
_MANIFEST_ROOT = _ROOT / "data_manifests" / "electricity" / "de_lu"


def main() -> int:
    freeze_payload = json.loads(
        (_MANIFEST_ROOT / "dataset_freeze_v1.json").read_text(encoding="utf-8")
    )
    smoke_payload = json.loads(
        (_MANIFEST_ROOT / "real_data_smoke_v1.json").read_text(encoding="utf-8")
    )
    freeze = electricity_dataset_freeze_manifest_from_payload(freeze_payload)
    smoke = real_data_smoke_evidence_from_payload(smoke_payload)

    if smoke.freeze_id != freeze.freeze_id or smoke.freeze_sha256 != freeze.freeze_sha256:
        raise ValueError("A6 smoke evidence is not bound to the committed A5 freeze identity.")
    expected_revisions = {
        partition.partition_id: partition.dataset_manifest.data_revision
        for partition in freeze.partitions
    }
    if dict(smoke.partition_revisions) != expected_revisions:
        raise ValueError("A6 smoke partition revisions do not match the committed A5 freeze.")

    print(f"valid: A5 {freeze.freeze_id}")
    print(f"valid: A6 {smoke.evidence_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
