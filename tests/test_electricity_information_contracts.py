from __future__ import annotations

import json
from pathlib import Path

import pytest

from tsfm_lab.domains.electricity.information import (
    AvailabilityEvidence,
    ElectricityFeatureInformationContract,
    FeatureTemporalRole,
    InformationProtocol,
    ModelVisibility,
    RelationToOrigin,
    VintageMode,
    information_contract_ledger_fingerprint,
    information_contract_ledger_payload,
    information_contracts_from_payload,
    validate_information_contracts,
)


_MANIFEST_DIR = (
    Path(__file__).resolve().parents[1]
    / "data_manifests"
    / "electricity"
    / "de_lu"
)
_LEDGER_PATH = _MANIFEST_DIR / "information_contracts.json"
_SOURCE_LEDGER_PATH = _MANIFEST_DIR / "sources.json"


def _contracts():
    return information_contracts_from_payload(
        json.loads(_LEDGER_PATH.read_text(encoding="utf-8"))
    )


def test_committed_information_contract_ledger_round_trips_canonically():
    payload = json.loads(_LEDGER_PATH.read_text(encoding="utf-8"))
    contracts = information_contracts_from_payload(payload)

    assert information_contract_ledger_payload(contracts) == payload
    assert information_contract_ledger_fingerprint(contracts) == (
        information_contract_ledger_fingerprint(tuple(reversed(contracts)))
    )


def test_strict_historical_inputs_are_admitted_across_research_protocols():
    by_id = {item.feature_id: item for item in _contracts()}
    price = by_id["lagged_day_ahead_price"]

    for protocol in InformationProtocol:
        admission = price.admission_for(protocol)
        assert admission.allowed
        assert admission.cutoff_value_verified


def test_load_forecast_final_state_is_t2_but_not_t3():
    by_id = {item.feature_id: item for item in _contracts()}
    load = by_id["entsoe_day_ahead_load_forecast_final_state"]

    assert not load.admission_for(InformationProtocol.STRICT_HISTORICAL).allowed
    assert not load.admission_for(InformationProtocol.BENCHMARK_CONTRACT).allowed

    t2 = load.admission_for(InformationProtocol.PUBLICATION_RULE_AUDITED)
    assert t2.allowed
    assert not t2.cutoff_value_verified
    assert t2.claim_boundary == "publication_rule_audited_vintage_unresolved"

    t3 = load.admission_for(InformationProtocol.POINT_IN_TIME_VINTAGE)
    assert not t3.allowed
    assert t3.claim_boundary == "exact_historical_vintage_required"


def test_fixed_18h_wind_solar_is_post_origin_and_oracle_only():
    by_id = {item.feature_id: item for item in _contracts()}
    fixed_da = by_id["entsoe_wind_solar_day_ahead_18_final_state"]

    assert fixed_da.relation_to_origin is RelationToOrigin.POST_ORIGIN
    for protocol in (
        InformationProtocol.STRICT_HISTORICAL,
        InformationProtocol.BENCHMARK_CONTRACT,
        InformationProtocol.PUBLICATION_RULE_AUDITED,
        InformationProtocol.POINT_IN_TIME_VINTAGE,
    ):
        assert not fixed_da.admission_for(protocol).allowed

    assert fixed_da.admission_for(InformationProtocol.FINAL_STATE_ORACLE).allowed


def test_current_wind_solar_final_state_remains_unresolved():
    by_id = {item.feature_id: item for item in _contracts()}
    current = by_id["entsoe_wind_solar_current_final_state"]

    assert current.relation_to_origin is RelationToOrigin.UNRESOLVED
    assert current.availability_evidence is AvailabilityEvidence.FINAL_STATE_MATERIALIZATION
    assert not current.admission_for(
        InformationProtocol.PUBLICATION_RULE_AUDITED
    ).allowed
    assert not current.admission_for(
        InformationProtocol.POINT_IN_TIME_VINTAGE
    ).allowed
    assert current.admission_for(InformationProtocol.FINAL_STATE_ORACLE).allowed


def test_synthetic_point_in_time_forecast_upgrades_to_t3():
    contract = ElectricityFeatureInformationContract(
        feature_id="synthetic_load_vintage",
        source_asset_id=None,
        bidding_zone="DE-LU",
        temporal_role=FeatureTemporalRole.FUTURE_FORECAST,
        availability_evidence=AvailabilityEvidence.POINT_IN_TIME_HISTORY,
        relation_to_origin=RelationToOrigin.PROVEN_PRE_ORIGIN,
        vintage_mode=VintageMode.POINT_IN_TIME,
        model_visibility=ModelVisibility.FORECAST_HORIZON,
        availability_note="Synthetic revision archive proves the value visible at origin.",
        claim_boundary="Test fixture only.",
    )

    t3 = contract.admission_for(InformationProtocol.POINT_IN_TIME_VINTAGE)
    assert t3.allowed
    assert t3.cutoff_value_verified
    assert t3.claim_boundary == "point_in_time_verified"


def test_contract_validation_rejects_future_forecast_with_no_origin_relation():
    with pytest.raises(ValueError, match="pre/post/unresolved"):
        ElectricityFeatureInformationContract(
            feature_id="bad",
            source_asset_id=None,
            bidding_zone="DE-LU",
            temporal_role=FeatureTemporalRole.FUTURE_FORECAST,
            availability_evidence=AvailabilityEvidence.PUBLICATION_RULE,
            relation_to_origin=RelationToOrigin.NOT_APPLICABLE,
            vintage_mode=VintageMode.FINAL_STATE,
            model_visibility=ModelVisibility.FORECAST_HORIZON,
            availability_note="bad",
            claim_boundary="bad",
        )


def test_contracts_can_be_cross_validated_against_source_ledger_ids():
    contracts = _contracts()
    source_payload = json.loads(_SOURCE_LEDGER_PATH.read_text(encoding="utf-8"))
    known = {asset["asset_id"] for asset in source_payload["assets"]}

    validate_information_contracts(contracts, known_source_asset_ids=known)

    with pytest.raises(ValueError, match="unknown source assets"):
        validate_information_contracts(
            contracts,
            known_source_asset_ids=known - {"entsoe_de_lu_wind_solar_forecast_candidate"},
        )
