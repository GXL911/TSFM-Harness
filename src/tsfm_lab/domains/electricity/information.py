from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from tsfm_lab._internal.canonical import fingerprint_json


class InformationProtocol(str, Enum):
    """Research protocol under which a feature may be model-visible."""

    STRICT_HISTORICAL = "t0_strict_historical"
    BENCHMARK_CONTRACT = "t1_benchmark_contract"
    PUBLICATION_RULE_AUDITED = "t2_publication_rule_audited"
    POINT_IN_TIME_VINTAGE = "t3_point_in_time_vintage"
    FINAL_STATE_ORACLE = "omega_final_state_oracle"


class FeatureTemporalRole(str, Enum):
    """Temporal meaning of a model feature at one forecast origin."""

    TARGET = "target"
    STATIC = "static"
    HISTORICAL_ACTUAL = "historical_actual"
    FUTURE_FORECAST = "future_forecast"


class AvailabilityEvidence(str, Enum):
    """Evidence supporting availability at the forecast origin."""

    DETERMINISTIC = "deterministic"
    HISTORICAL_OBSERVATION = "historical_observation"
    BENCHMARK_CONTRACT = "benchmark_contract"
    PUBLICATION_RULE = "publication_rule"
    POINT_IN_TIME_HISTORY = "point_in_time_history"
    FINAL_STATE_MATERIALIZATION = "final_state_materialization"


class RelationToOrigin(str, Enum):
    """What the evidence proves about the feature relative to the forecast origin."""

    NOT_APPLICABLE = "not_applicable"
    PROVEN_PRE_ORIGIN = "proven_pre_origin"
    POST_ORIGIN = "post_origin"
    UNRESOLVED = "unresolved"


class VintageMode(str, Enum):
    """How the numeric value in the dataset was materialized."""

    NOT_APPLICABLE = "not_applicable"
    HISTORICAL_MATERIALIZED = "historical_materialized"
    BENCHMARK_MATERIALIZED = "benchmark_materialized"
    FINAL_STATE = "final_state"
    POINT_IN_TIME = "point_in_time"


class ModelVisibility(str, Enum):
    """Where the value may appear in a forecasting request."""

    TARGET_ONLY = "target_only"
    STATIC = "static"
    HISTORICAL_CONTEXT = "historical_context"
    FORECAST_HORIZON = "forecast_horizon"


@dataclass(frozen=True)
class ProtocolAdmission:
    """Derived admission result; never stronger than the evidence contract."""

    protocol: InformationProtocol
    allowed: bool
    cutoff_value_verified: bool
    claim_boundary: str
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "allowed": self.allowed,
            "cutoff_value_verified": self.cutoff_value_verified,
            "claim_boundary": self.claim_boundary,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ElectricityFeatureInformationContract:
    """Evidence-graded information contract for one electricity feature.

    The source ledger answers *where the data came from*. This contract answers
    *what the feature means at a forecast origin* and which research claims may
    legitimately use that materialization.

    A publication rule may prove that a forecast *class* existed before the
    origin without proving that today's final materialized numeric value equals
    the value visible at that origin. That distinction is intentional.
    """

    feature_id: str
    source_asset_id: str | None
    bidding_zone: str
    temporal_role: FeatureTemporalRole
    availability_evidence: AvailabilityEvidence
    relation_to_origin: RelationToOrigin
    vintage_mode: VintageMode
    model_visibility: ModelVisibility
    availability_note: str
    claim_boundary: str
    notes: str = ""

    def __post_init__(self) -> None:
        for label in ("feature_id", "bidding_zone", "availability_note", "claim_boundary"):
            raw = getattr(self, label)
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, raw.strip())

        if self.source_asset_id is not None:
            if not isinstance(self.source_asset_id, str) or not self.source_asset_id.strip():
                raise ValueError("source_asset_id must be None or a non-empty string.")
            object.__setattr__(self, "source_asset_id", self.source_asset_id.strip())

        if not isinstance(self.notes, str):
            raise TypeError("notes must be a string.")

        object.__setattr__(self, "temporal_role", FeatureTemporalRole(self.temporal_role))
        object.__setattr__(
            self,
            "availability_evidence",
            AvailabilityEvidence(self.availability_evidence),
        )
        object.__setattr__(
            self,
            "relation_to_origin",
            RelationToOrigin(self.relation_to_origin),
        )
        object.__setattr__(self, "vintage_mode", VintageMode(self.vintage_mode))
        object.__setattr__(
            self,
            "model_visibility",
            ModelVisibility(self.model_visibility),
        )

        self._validate_semantics()

    def _validate_semantics(self) -> None:
        if self.temporal_role is FeatureTemporalRole.TARGET:
            if self.model_visibility is not ModelVisibility.TARGET_ONLY:
                raise ValueError("target features must use target_only model_visibility.")
            if self.relation_to_origin is not RelationToOrigin.NOT_APPLICABLE:
                raise ValueError("target feature relation_to_origin must be not_applicable.")
            return

        if self.temporal_role is FeatureTemporalRole.STATIC:
            if self.availability_evidence is not AvailabilityEvidence.DETERMINISTIC:
                raise ValueError("static features must use deterministic availability evidence.")
            if self.relation_to_origin is not RelationToOrigin.NOT_APPLICABLE:
                raise ValueError("static feature relation_to_origin must be not_applicable.")
            if self.vintage_mode is not VintageMode.NOT_APPLICABLE:
                raise ValueError("static features must use vintage_mode=not_applicable.")
            if self.model_visibility is not ModelVisibility.STATIC:
                raise ValueError("static features must use static model_visibility.")
            return

        if self.temporal_role is FeatureTemporalRole.HISTORICAL_ACTUAL:
            if self.availability_evidence not in {
                AvailabilityEvidence.HISTORICAL_OBSERVATION,
                AvailabilityEvidence.POINT_IN_TIME_HISTORY,
            }:
                raise ValueError(
                    "historical_actual features require historical_observation or "
                    "point_in_time_history evidence."
                )
            if self.relation_to_origin is not RelationToOrigin.PROVEN_PRE_ORIGIN:
                raise ValueError(
                    "historical_actual features must be proven_pre_origin; "
                    "publication lag belongs in the task availability contract."
                )
            if self.vintage_mode not in {
                VintageMode.HISTORICAL_MATERIALIZED,
                VintageMode.POINT_IN_TIME,
            }:
                raise ValueError(
                    "historical_actual features require historical_materialized or "
                    "point_in_time vintage mode."
                )
            if self.model_visibility is not ModelVisibility.HISTORICAL_CONTEXT:
                raise ValueError(
                    "historical_actual features must use historical_context visibility."
                )
            return

        if self.temporal_role is FeatureTemporalRole.FUTURE_FORECAST:
            if self.model_visibility is not ModelVisibility.FORECAST_HORIZON:
                raise ValueError(
                    "future_forecast features must use forecast_horizon visibility."
                )
            if self.relation_to_origin is RelationToOrigin.NOT_APPLICABLE:
                raise ValueError(
                    "future_forecast features must declare pre/post/unresolved origin relation."
                )
            if self.vintage_mode is VintageMode.NOT_APPLICABLE:
                raise ValueError("future_forecast features must declare a vintage mode.")
            if self.availability_evidence in {
                AvailabilityEvidence.DETERMINISTIC,
                AvailabilityEvidence.HISTORICAL_OBSERVATION,
            }:
                raise ValueError(
                    "future_forecast features cannot use deterministic/historical "
                    "observation evidence."
                )

    @property
    def strict_historical_safe(self) -> bool:
        if self.temporal_role is FeatureTemporalRole.STATIC:
            return True
        return (
            self.temporal_role is FeatureTemporalRole.HISTORICAL_ACTUAL
            and self.relation_to_origin is RelationToOrigin.PROVEN_PRE_ORIGIN
            and self.vintage_mode
            in {VintageMode.HISTORICAL_MATERIALIZED, VintageMode.POINT_IN_TIME}
        )

    def admission_for(self, protocol: InformationProtocol | str) -> ProtocolAdmission:
        protocol = InformationProtocol(protocol)

        if self.model_visibility is ModelVisibility.TARGET_ONLY:
            return ProtocolAdmission(
                protocol=protocol,
                allowed=False,
                cutoff_value_verified=False,
                claim_boundary="target_not_model_input",
                reason="Target truth cannot be exposed as a same-horizon model input.",
            )

        if protocol is InformationProtocol.FINAL_STATE_ORACLE:
            return ProtocolAdmission(
                protocol=protocol,
                allowed=True,
                cutoff_value_verified=self.strict_historical_safe
                or (
                    self.vintage_mode is VintageMode.POINT_IN_TIME
                    and self.relation_to_origin is RelationToOrigin.PROVEN_PRE_ORIGIN
                ),
                claim_boundary="oracle_only",
                reason=(
                    "Oracle protocol may expose final/post-origin materializations, "
                    "but cannot support a deployment-time information-set claim."
                ),
            )

        if self.strict_historical_safe:
            return ProtocolAdmission(
                protocol=protocol,
                allowed=True,
                cutoff_value_verified=True,
                claim_boundary="strict_historical",
                reason=(
                    "Feature is deterministic/static or historical context proven pre-origin. "
                    "Task-level publication-lag clipping still applies to realized observations."
                ),
            )

        if protocol is InformationProtocol.STRICT_HISTORICAL:
            return ProtocolAdmission(
                protocol=protocol,
                allowed=False,
                cutoff_value_verified=False,
                claim_boundary="strict_historical_only",
                reason="T0 excludes stochastic future-forecast covariates.",
            )

        if protocol is InformationProtocol.BENCHMARK_CONTRACT:
            allowed = (
                self.temporal_role is FeatureTemporalRole.FUTURE_FORECAST
                and self.availability_evidence is AvailabilityEvidence.BENCHMARK_CONTRACT
                and self.relation_to_origin is RelationToOrigin.PROVEN_PRE_ORIGIN
                and self.vintage_mode is VintageMode.BENCHMARK_MATERIALIZED
            )
            return ProtocolAdmission(
                protocol=protocol,
                allowed=allowed,
                cutoff_value_verified=False,
                claim_boundary=(
                    "benchmark_contract"
                    if allowed
                    else "not_admitted_by_benchmark_contract"
                ),
                reason=(
                    "Allowed by an explicit benchmark-level ex-ante availability contract; "
                    "not independently verified as a point-in-time historical revision."
                    if allowed
                    else (
                        "Feature lacks the exact benchmark-contract "
                        "evidence/materialization required."
                    )
                ),
            )

        if protocol is InformationProtocol.PUBLICATION_RULE_AUDITED:
            allowed = (
                self.temporal_role is FeatureTemporalRole.FUTURE_FORECAST
                and self.availability_evidence is AvailabilityEvidence.PUBLICATION_RULE
                and self.relation_to_origin is RelationToOrigin.PROVEN_PRE_ORIGIN
                and self.vintage_mode in {VintageMode.FINAL_STATE, VintageMode.POINT_IN_TIME}
            )
            verified = allowed and self.vintage_mode is VintageMode.POINT_IN_TIME
            return ProtocolAdmission(
                protocol=protocol,
                allowed=allowed,
                cutoff_value_verified=verified,
                claim_boundary=(
                    "publication_rule_audited_point_in_time"
                    if verified
                    else (
                        "publication_rule_audited_vintage_unresolved"
                        if allowed
                        else "not_admitted_by_publication_rule"
                    )
                ),
                reason=(
                    "Product class is proven pre-origin by publication rules; "
                    "the final-state numeric value is not claimed to equal the "
                    "historical cutoff value."
                    if allowed and not verified
                    else (
                        "Product class is pre-origin and the materialized value is point-in-time."
                        if verified
                        else (
                            "Feature is post-origin, unresolved, or lacks "
                            "publication-rule evidence."
                        )
                    )
                ),
            )

        if protocol is InformationProtocol.POINT_IN_TIME_VINTAGE:
            allowed = (
                self.temporal_role is FeatureTemporalRole.FUTURE_FORECAST
                and self.availability_evidence is AvailabilityEvidence.POINT_IN_TIME_HISTORY
                and self.relation_to_origin is RelationToOrigin.PROVEN_PRE_ORIGIN
                and self.vintage_mode is VintageMode.POINT_IN_TIME
            )
            return ProtocolAdmission(
                protocol=protocol,
                allowed=allowed,
                cutoff_value_verified=allowed,
                claim_boundary=(
                    "point_in_time_verified"
                    if allowed
                    else "exact_historical_vintage_required"
                ),
                reason=(
                    "Historical revision/archive evidence proves the numeric value "
                    "visible at the origin."
                    if allowed
                    else "T3 requires point-in-time historical revision evidence."
                ),
            )

        raise AssertionError(f"unhandled protocol: {protocol!r}")

    def identity_payload(self) -> dict[str, object]:
        return {
            "feature_id": self.feature_id,
            "source_asset_id": self.source_asset_id,
            "bidding_zone": self.bidding_zone,
            "temporal_role": self.temporal_role.value,
            "availability_evidence": self.availability_evidence.value,
            "relation_to_origin": self.relation_to_origin.value,
            "vintage_mode": self.vintage_mode.value,
            "model_visibility": self.model_visibility.value,
            "availability_note": self.availability_note,
            "claim_boundary": self.claim_boundary,
            "notes": self.notes,
        }

    def admission_matrix(self) -> dict[str, dict[str, object]]:
        return {
            protocol.value: self.admission_for(protocol).to_dict()
            for protocol in InformationProtocol
        }

    def to_dict(self) -> dict[str, object]:
        return {
            **self.identity_payload(),
            "protocol_admission": self.admission_matrix(),
        }


_INPUT_FIELDS = {
    "feature_id",
    "source_asset_id",
    "bidding_zone",
    "temporal_role",
    "availability_evidence",
    "relation_to_origin",
    "vintage_mode",
    "model_visibility",
    "availability_note",
    "claim_boundary",
    "notes",
}


def validate_information_contracts(
    contracts: tuple[ElectricityFeatureInformationContract, ...],
    *,
    known_source_asset_ids: Iterable[str] | None = None,
) -> None:
    if not isinstance(contracts, tuple) or not contracts:
        raise ValueError("information-contract ledger must be a non-empty tuple.")
    if not all(isinstance(item, ElectricityFeatureInformationContract) for item in contracts):
        raise TypeError(
            "information-contract ledger must contain ElectricityFeatureInformationContract values."
        )

    feature_ids = [item.feature_id for item in contracts]
    if len(feature_ids) != len(set(feature_ids)):
        raise ValueError("information-contract feature_id values must be unique.")

    if known_source_asset_ids is not None:
        known = set(known_source_asset_ids)
        missing = sorted(
            {
                item.source_asset_id
                for item in contracts
                if item.source_asset_id is not None and item.source_asset_id not in known
            }
        )
        if missing:
            raise ValueError(f"information contracts reference unknown source assets: {missing}.")


def information_contract_ledger_payload(
    contracts: tuple[ElectricityFeatureInformationContract, ...],
) -> dict[str, object]:
    validate_information_contracts(contracts)
    return {
        "schema_version": 1,
        "contracts": [
            item.to_dict() for item in sorted(contracts, key=lambda item: item.feature_id)
        ],
    }


def information_contract_ledger_fingerprint(
    contracts: tuple[ElectricityFeatureInformationContract, ...],
) -> str:
    return fingerprint_json(information_contract_ledger_payload(contracts))


def information_contracts_from_payload(
    payload: dict[str, object],
) -> tuple[ElectricityFeatureInformationContract, ...]:
    if not isinstance(payload, dict):
        raise TypeError("information-contract ledger payload must be a dict.")
    if payload.get("schema_version") != 1:
        raise ValueError("information-contract ledger schema_version must be 1.")

    raw_contracts = payload.get("contracts")
    if not isinstance(raw_contracts, list) or not raw_contracts:
        raise ValueError("information-contract ledger contracts must be a non-empty list.")

    contracts: list[ElectricityFeatureInformationContract] = []
    for index, raw in enumerate(raw_contracts):
        if not isinstance(raw, dict):
            raise TypeError(f"information contract {index} must be an object.")
        unknown = set(raw) - _INPUT_FIELDS - {"protocol_admission"}
        missing = _INPUT_FIELDS - set(raw)
        if unknown:
            raise ValueError(
                f"information contract {index} has unknown fields: {sorted(unknown)}."
            )
        if missing:
            raise ValueError(
                f"information contract {index} is missing fields: {sorted(missing)}."
            )

        contract = ElectricityFeatureInformationContract(
            **{field: raw[field] for field in _INPUT_FIELDS}  # type: ignore[arg-type]
        )
        declared = raw.get("protocol_admission")
        if declared is not None and declared != contract.admission_matrix():
            raise ValueError(
                f"information contract {contract.feature_id!r} has inconsistent "
                "protocol_admission."
            )
        contracts.append(contract)

    result = tuple(contracts)
    validate_information_contracts(result)
    return result
