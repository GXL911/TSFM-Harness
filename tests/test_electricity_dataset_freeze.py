from __future__ import annotations

import json
from pathlib import Path

import pytest

from tsfm_lab.domains.electricity import (
    InformationProtocol,
    electricity_dataset_freeze_manifest_from_payload,
    freeze_smard_day_ahead_price_dataset,
    information_contracts_from_payload,
    source_ledger_from_payload,
)

_ROOT = Path(__file__).resolve().parents[1]
_MANIFEST_ROOT = _ROOT / "data_manifests" / "electricity" / "de_lu"
_FIXTURE_ROOT = _ROOT / "tests" / "fixtures" / "smard"
_TARGET_ASSET_ID = "smard_de_lu_day_ahead_price"


def _contracts_and_source():
    source_payload = json.loads((_MANIFEST_ROOT / "sources.json").read_text(encoding="utf-8"))
    information_payload = json.loads(
        (_MANIFEST_ROOT / "information_contracts.json").read_text(encoding="utf-8")
    )
    sources = source_ledger_from_payload(source_payload)
    contracts = information_contracts_from_payload(information_payload)
    source = next(item for item in sources if item.asset_id == _TARGET_ASSET_ID)
    return contracts, source


def _freeze(raw_paths, *, start: str, end: str):
    contracts, source = _contracts_and_source()
    return freeze_smard_day_ahead_price_dataset(
        raw_paths,
        source_asset=source,
        information_contracts=contracts,
        start_delivery_day=start,
        end_delivery_day=end,
    )


def test_h60_dst_long_freezes_as_one_25_period_native_partition() -> None:
    bundle = _freeze(
        (_FIXTURE_ROOT / "smard_h60_dst_long_2024-10-27.csv",),
        start="2024-10-27",
        end="2024-10-27",
    )

    assert bundle.manifest.information_protocol is InformationProtocol.STRICT_HISTORICAL
    assert len(bundle.partitions) == 1
    partition = bundle.partitions[0]
    assert partition.freeze.partition_id == "h60"
    assert partition.freeze.frequency == "60min"
    assert partition.manifest.row_count == 25
    assert len(partition.dataset.frame) == 25
    assert partition.dataset.spec.data_revision == partition.manifest.data_revision


def test_m15_dst_long_freezes_as_one_100_period_native_partition() -> None:
    bundle = _freeze(
        (_FIXTURE_ROOT / "smard_m15_dst_long_2025-10-26.csv",),
        start="2025-10-26",
        end="2025-10-26",
    )

    assert len(bundle.partitions) == 1
    partition = bundle.partitions[0]
    assert partition.freeze.partition_id == "m15"
    assert partition.freeze.frequency == "15min"
    assert partition.manifest.row_count == 100


def test_incomplete_delivery_days_cannot_be_frozen() -> None:
    with pytest.raises(ValueError, match="exact complete A1 market grid"):
        _freeze(
            (_FIXTURE_ROOT / "smard_regime_boundary_2025-09-30_2025-10-01.csv",),
            start="2025-09-30",
            end="2025-10-01",
        )


def test_conflicting_valid_overlap_fails_closed(tmp_path: Path) -> None:
    original = _FIXTURE_ROOT / "smard_h60_dst_long_2024-10-27.csv"
    changed = tmp_path / "changed.csv"
    text = original.read_text(encoding="utf-8-sig")
    changed.write_text(text.replace(";94.14\n", ";94.15\n", 4), encoding="utf-8-sig")

    with pytest.raises(ValueError, match="overlapping normalized SMARD exports disagree"):
        _freeze(
            (original, changed),
            start="2024-10-27",
            end="2024-10-27",
        )


def test_raw_provenance_changes_freeze_id_not_semantic_dataset_revision(
    tmp_path: Path,
) -> None:
    original = _FIXTURE_ROOT / "smard_h60_dst_long_2024-10-27.csv"
    recaptured = tmp_path / "recaptured.csv"
    lines = original.read_text(encoding="utf-8-sig").splitlines()
    lines[0] += ";Ignored provenance column"
    lines[1:] = [line + ";same" for line in lines[1:]]
    recaptured.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    single = _freeze((original,), start="2024-10-27", end="2024-10-27")
    dual = _freeze((original, recaptured), start="2024-10-27", end="2024-10-27")

    assert (
        single.partitions[0].manifest.data_revision
        == dual.partitions[0].manifest.data_revision
    )
    assert single.manifest.freeze_id != dual.manifest.freeze_id
    assert len(single.manifest.source_artifact_digests) == 1
    assert len(dual.manifest.source_artifact_digests) == 2


def test_committed_v1_freeze_manifest_is_self_consistent() -> None:
    payload = json.loads(
        (_MANIFEST_ROOT / "dataset_freeze_v1.json").read_text(encoding="utf-8")
    )
    freeze = electricity_dataset_freeze_manifest_from_payload(payload)

    assert freeze.dataset_family_id == "de_lu_day_ahead_price_v1"
    assert freeze.information_protocol is InformationProtocol.STRICT_HISTORICAL
    assert freeze.source_asset_id == _TARGET_ASSET_ID
    assert freeze.information_feature_ids == (
        "calendar_market_structure",
        "lagged_day_ahead_price",
    )
    assert freeze.start_delivery_day == "2024-01-01"
    assert freeze.end_delivery_day == "2026-08-30"
    assert freeze.freeze_sha256 == (
        "01b02cc80f53530c848645e751607b6910d9b01e3e2a8c6e5abb8cfc52e473b8"
    )
    assert [item.partition_id for item in freeze.partitions] == ["h60", "m15"]
    assert [item.dataset_manifest.row_count for item in freeze.partitions] == [15335, 32064]
    assert [item.dataset_manifest.revision_sha256 for item in freeze.partitions] == [
        "a9fb435b55a412920f3b2ce7196e17f5cda0ce9bc057ced9047d15421ac443a2",
        "8477e81a1483e80505e4b758a92057f074e2682579b67669416bdac1278c2fde",
    ]


def test_tampered_committed_freeze_identity_is_rejected() -> None:
    payload = json.loads(
        (_MANIFEST_ROOT / "dataset_freeze_v1.json").read_text(encoding="utf-8")
    )
    payload["end_delivery_day"] = "2026-08-29"

    with pytest.raises(ValueError):
        electricity_dataset_freeze_manifest_from_payload(payload)


def test_tampered_partition_revision_is_rejected() -> None:
    payload = json.loads(
        (_MANIFEST_ROOT / "dataset_freeze_v1.json").read_text(encoding="utf-8")
    )
    payload["partitions"][0]["dataset_manifest"]["data_revision"] = "sha256:" + "0" * 64

    with pytest.raises(ValueError, match="partition data_revision"):
        electricity_dataset_freeze_manifest_from_payload(payload)
