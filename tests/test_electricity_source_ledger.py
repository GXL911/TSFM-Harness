from __future__ import annotations

import json
from pathlib import Path

from tsfm_lab.domains.electricity.source import (
    source_ledger_fingerprint,
    source_ledger_from_payload,
    source_ledger_payload,
)

_LEDGER_PATH = (
    Path(__file__).resolve().parents[1]
    / "data_manifests"
    / "electricity"
    / "de_lu"
    / "sources.json"
)


def _assets():
    payload = json.loads(_LEDGER_PATH.read_text(encoding="utf-8"))
    return source_ledger_from_payload(payload)


def test_committed_de_lu_source_ledger_round_trips_canonically():
    payload = json.loads(_LEDGER_PATH.read_text(encoding="utf-8"))
    assets = source_ledger_from_payload(payload)
    rendered = source_ledger_payload(assets)

    assert rendered == payload
    assert source_ledger_fingerprint(assets) == source_ledger_fingerprint(
        tuple(reversed(assets))
    )


def test_smard_is_primary_reusable_target_and_historical_actual_source():
    by_id = {asset.asset_id: asset for asset in _assets()}

    price = by_id["smard_de_lu_day_ahead_price"]
    load = by_id["smard_de_lu_actual_load"]

    assert price.semantic_role == "target_truth"
    assert price.redistribution_policy == "cc_by_4_0"
    assert price.attribution == "Bundesnetzagentur | SMARD.de"
    assert price.first_supported_delivery_day == "2018-10-01"
    assert not price.auction_time_model_input_allowed

    assert load.semantic_role == "historical_actual"
    assert load.redistribution_policy == "cc_by_4_0"
    assert load.auction_time_model_input_allowed


def test_forecast_candidates_fail_closed_until_vintage_audit():
    candidates = [asset for asset in _assets() if asset.semantic_role == "forecast_candidate"]

    assert candidates
    assert all(asset.vintage_status == "requires_audit" for asset in candidates)
    assert all(not asset.auction_time_model_input_allowed for asset in candidates)
    assert not any(asset.vintage_status == "historical_vintage_proven" for asset in candidates)


def test_entsoe_de_lu_identity_is_explicit_for_crosscheck_and_vintage_audit():
    by_id = {asset.asset_id: asset for asset in _assets()}

    price = by_id["entsoe_de_lu_day_ahead_price_crosscheck"]
    load_forecast = by_id["entsoe_de_lu_day_ahead_load_forecast_candidate"]

    assert "10Y1001A1001A82H" in (price.source_identifier or "")
    assert "documentType=A44" in (price.source_identifier or "")
    assert "10Y1001A1001A82H" in (load_forecast.source_identifier or "")
    assert "6.1.B" in (load_forecast.source_identifier or "")


def test_epex_is_verification_only_not_model_input_or_bulk_primary_source():
    epex = next(
        asset
        for asset in _assets()
        if asset.asset_id == "epex_de_lu_day_ahead_market_rule_verification"
    )

    assert epex.semantic_role == "market_rule_verification"
    assert epex.redistribution_policy == "source_terms_only"
    assert not epex.auction_time_model_input_allowed
