from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tsfm_lab.domains.electricity.capture import (
    raw_capture_record_from_dict,
    record_raw_capture,
)
from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    delivery_day_calendar,
    market_regime_for_delivery_day,
)
from tsfm_lab.domains.electricity.source import source_ledger_from_payload

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SOURCE_LEDGER_PATH = (
    _REPO_ROOT / "data_manifests" / "electricity" / "de_lu" / "sources.json"
)
_CAPTURE_PLAN_PATH = (
    _REPO_ROOT / "data_manifests" / "electricity" / "de_lu" / "capture_plan.json"
)


def _source_asset(asset_id: str):
    payload = json.loads(_SOURCE_LEDGER_PATH.read_text(encoding="utf-8"))
    assets = source_ledger_from_payload(payload)
    return next(asset for asset in assets if asset.asset_id == asset_id)


def test_raw_capture_binds_exact_bytes_to_declared_source(tmp_path: Path):
    raw = tmp_path / "smard_price_export.csv"
    raw_bytes = b"timestamp;price\n2026-01-15T00:00;80.5\n"
    raw.write_bytes(raw_bytes)

    record = record_raw_capture(
        raw,
        source_asset=_source_asset("smard_de_lu_day_ahead_price"),
        captured_at_utc="2026-09-21T04:50:00Z",
        requested_start_delivery_day="2026-01-15",
        requested_end_delivery_day="2026-01-15",
        source_reference="SMARD official download center export; DE-LU day-ahead price",
        observed_coverage_start="2026-01-15T00:00:00+01:00",
        observed_coverage_end="2026-01-16T00:00:00+01:00",
        observed_resolution="PT15M",
    )

    assert record.asset_id == "smard_de_lu_day_ahead_price"
    assert record.raw_filename == raw.name
    assert record.raw_byte_size == len(raw_bytes)
    assert record.raw_sha256 == hashlib.sha256(raw_bytes).hexdigest()
    assert len(record.capture_id) == 64
    assert raw_capture_record_from_dict(record.to_dict()) == record


def test_raw_capture_digest_changes_when_file_bytes_change(tmp_path: Path):
    raw = tmp_path / "capture.csv"
    asset = _source_asset("smard_de_lu_day_ahead_price")
    kwargs = dict(
        source_asset=asset,
        captured_at_utc="2026-09-21T04:50:00Z",
        requested_start_delivery_day="2026-01-15",
        requested_end_delivery_day="2026-01-15",
        source_reference="same official export request",
    )

    raw.write_bytes(b"first")
    first = record_raw_capture(raw, **kwargs)
    raw.write_bytes(b"second")
    second = record_raw_capture(raw, **kwargs)

    assert first.raw_sha256 != second.raw_sha256
    assert first.capture_id != second.capture_id


def test_raw_capture_rejects_empty_files_and_pre_scope_requests(tmp_path: Path):
    raw = tmp_path / "empty.csv"
    raw.write_bytes(b"")
    asset = _source_asset("smard_de_lu_day_ahead_price")

    with pytest.raises(ValueError, match="must not be empty"):
        record_raw_capture(
            raw,
            source_asset=asset,
            captured_at_utc="2026-09-21T04:50:00Z",
            requested_start_delivery_day="2024-01-15",
            requested_end_delivery_day="2024-01-15",
            source_reference="SMARD official export",
        )

    raw.write_bytes(b"non-empty")
    with pytest.raises(ValueError, match="predates source asset support start"):
        record_raw_capture(
            raw,
            source_asset=asset,
            captured_at_utc="2026-09-21T04:50:00Z",
            requested_start_delivery_day="2018-09-30",
            requested_end_delivery_day="2018-09-30",
            source_reference="SMARD official export",
        )


def test_raw_capture_requires_utc_capture_timestamp(tmp_path: Path):
    raw = tmp_path / "capture.csv"
    raw.write_bytes(b"data")

    with pytest.raises(ValueError, match="expressed in UTC"):
        record_raw_capture(
            raw,
            source_asset=_source_asset("smard_de_lu_day_ahead_price"),
            captured_at_utc="2026-09-21T12:50:00+08:00",
            requested_start_delivery_day="2026-01-15",
            requested_end_delivery_day="2026-01-15",
            source_reference="SMARD official export",
        )


def test_representative_capture_plan_matches_a1_market_calendar():
    payload = json.loads(_CAPTURE_PLAN_PATH.read_text(encoding="utf-8"))

    assert payload["schema_version"] == 1
    assert payload["scope_id"] == DE_LU_DAY_AHEAD_SCOPE.scope_id
    assert payload["asset_id"] == "smard_de_lu_day_ahead_price"
    cases = payload["cases"]
    assert len(cases) == 8
    assert len({case["case_id"] for case in cases}) == len(cases)

    for case in cases:
        regime = market_regime_for_delivery_day(
            DE_LU_DAY_AHEAD_SCOPE,
            case["delivery_day"],
        )
        calendar = delivery_day_calendar(
            DE_LU_DAY_AHEAD_SCOPE,
            case["delivery_day"],
        )
        assert regime.regime_id == case["expected_regime_id"]
        assert len(calendar) == case["expected_periods"]

    by_id = {case["case_id"]: case for case in cases}
    assert by_id["regime_boundary_h60"]["delivery_day"] == "2025-09-30"
    assert by_id["regime_boundary_m15"]["delivery_day"] == "2025-10-01"
    assert by_id["m15_dst_long"]["delivery_day"] == "2025-10-26"
