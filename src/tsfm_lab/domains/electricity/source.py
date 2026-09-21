from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal
from urllib.parse import urlparse

from tsfm_lab._internal.canonical import fingerprint_json

SourceRole = Literal[
    "target_truth",
    "historical_actual",
    "forecast_candidate",
    "cross_check",
    "market_rule_verification",
]
VintageStatus = Literal[
    "not_applicable",
    "requires_audit",
    "historical_vintage_proven",
]
RedistributionPolicy = Literal[
    "cc_by_4_0",
    "source_terms_only",
]

_ALLOWED_ROLES = {
    "target_truth",
    "historical_actual",
    "forecast_candidate",
    "cross_check",
    "market_rule_verification",
}
_ALLOWED_VINTAGE_STATUS = {
    "not_applicable",
    "requires_audit",
    "historical_vintage_proven",
}
_ALLOWED_REDISTRIBUTION = {"cc_by_4_0", "source_terms_only"}
_INPUT_FIELDS = {
    "asset_id",
    "provider",
    "semantic_role",
    "official_url",
    "bidding_zone",
    "first_supported_delivery_day",
    "native_resolution",
    "unit",
    "redistribution_policy",
    "attribution",
    "vintage_status",
    "source_identifier",
    "max_capture_span_days",
    "notes",
}


@dataclass(frozen=True)
class ElectricitySourceAsset:
    """One narrow external data/source contract for the electricity domain.

    This is a provenance and admissibility ledger, not a downloader abstraction.
    A source may be known and useful without being admissible as model-visible
    auction-time information.
    """

    asset_id: str
    provider: str
    semantic_role: SourceRole
    official_url: str
    bidding_zone: str
    first_supported_delivery_day: str | None
    native_resolution: str
    unit: str | None
    redistribution_policy: RedistributionPolicy
    attribution: str
    vintage_status: VintageStatus = "not_applicable"
    source_identifier: str | None = None
    max_capture_span_days: int | None = None
    notes: str = ""

    def __post_init__(self) -> None:
        for label in (
            "asset_id",
            "provider",
            "official_url",
            "bidding_zone",
            "native_resolution",
        ):
            raw = getattr(self, label)
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, raw.strip())

        if self.semantic_role not in _ALLOWED_ROLES:
            raise ValueError(f"unsupported semantic_role: {self.semantic_role!r}.")
        if self.vintage_status not in _ALLOWED_VINTAGE_STATUS:
            raise ValueError(f"unsupported vintage_status: {self.vintage_status!r}.")
        if self.redistribution_policy not in _ALLOWED_REDISTRIBUTION:
            raise ValueError(
                f"unsupported redistribution_policy: {self.redistribution_policy!r}."
            )

        parsed = urlparse(self.official_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("official_url must be an absolute HTTPS URL.")

        if self.first_supported_delivery_day is not None:
            try:
                parsed_day = date.fromisoformat(self.first_supported_delivery_day)
            except ValueError as exc:
                raise ValueError(
                    "first_supported_delivery_day must be an ISO date YYYY-MM-DD."
                ) from exc
            object.__setattr__(
                self,
                "first_supported_delivery_day",
                parsed_day.isoformat(),
            )

        if self.unit is not None and (not isinstance(self.unit, str) or not self.unit.strip()):
            raise ValueError("unit must be None or a non-empty string.")
        if self.source_identifier is not None and (
            not isinstance(self.source_identifier, str) or not self.source_identifier.strip()
        ):
            raise ValueError("source_identifier must be None or a non-empty string.")
        if self.max_capture_span_days is not None and (
            type(self.max_capture_span_days) is not int or self.max_capture_span_days < 1
        ):
            raise ValueError("max_capture_span_days must be None or a positive integer.")
        if not isinstance(self.attribution, str) or not self.attribution.strip():
            raise ValueError("attribution must be a non-empty string.")
        if not isinstance(self.notes, str):
            raise TypeError("notes must be a string.")

        if self.semantic_role == "forecast_candidate" and self.vintage_status == "not_applicable":
            raise ValueError(
                "forecast_candidate assets must declare requires_audit or "
                "historical_vintage_proven."
            )
        if self.vintage_status == "historical_vintage_proven" and self.semantic_role != "forecast_candidate":
            raise ValueError(
                "historical_vintage_proven is only meaningful for forecast_candidate assets."
            )

    @property
    def auction_time_model_input_allowed(self) -> bool:
        """Whether this source class may contribute model-visible cutoff-safe values.

        Historical actuals are admissible only through the existing availability
        / publication-lag machinery. Forecast candidates remain blocked until a
        historical-vintage audit proves that cutoff-time revisions are recoverable.
        """

        if self.semantic_role == "historical_actual":
            return True
        if self.semantic_role == "forecast_candidate":
            return self.vintage_status == "historical_vintage_proven"
        return False

    def identity_payload(self) -> dict[str, object]:
        return {
            "asset_id": self.asset_id,
            "provider": self.provider,
            "semantic_role": self.semantic_role,
            "official_url": self.official_url,
            "bidding_zone": self.bidding_zone,
            "first_supported_delivery_day": self.first_supported_delivery_day,
            "native_resolution": self.native_resolution,
            "unit": self.unit,
            "redistribution_policy": self.redistribution_policy,
            "attribution": self.attribution,
            "vintage_status": self.vintage_status,
            "source_identifier": self.source_identifier,
            "max_capture_span_days": self.max_capture_span_days,
            "notes": self.notes,
        }

    def to_dict(self) -> dict[str, object]:
        return {
            **self.identity_payload(),
            "auction_time_model_input_allowed": self.auction_time_model_input_allowed,
        }


def validate_source_ledger(assets: tuple[ElectricitySourceAsset, ...]) -> None:
    """Validate one source ledger without performing network acquisition."""

    if not isinstance(assets, tuple) or not assets:
        raise ValueError("source ledger must be a non-empty tuple.")
    if not all(isinstance(asset, ElectricitySourceAsset) for asset in assets):
        raise TypeError("source ledger must contain ElectricitySourceAsset values.")
    asset_ids = [asset.asset_id for asset in assets]
    if len(asset_ids) != len(set(asset_ids)):
        raise ValueError("source ledger asset_id values must be unique.")


def source_ledger_payload(assets: tuple[ElectricitySourceAsset, ...]) -> dict[str, object]:
    validate_source_ledger(assets)
    return {
        "schema_version": 1,
        "assets": [asset.to_dict() for asset in sorted(assets, key=lambda item: item.asset_id)],
    }


def source_ledger_fingerprint(assets: tuple[ElectricitySourceAsset, ...]) -> str:
    """Fingerprint the declared source contract, not downloaded raw bytes."""

    return fingerprint_json(source_ledger_payload(assets))


def source_ledger_from_payload(payload: dict[str, object]) -> tuple[ElectricitySourceAsset, ...]:
    """Parse and verify a committed source-ledger JSON payload."""

    if not isinstance(payload, dict):
        raise TypeError("source ledger payload must be a dict.")
    if payload.get("schema_version") != 1:
        raise ValueError("source ledger schema_version must be 1.")
    raw_assets = payload.get("assets")
    if not isinstance(raw_assets, list) or not raw_assets:
        raise ValueError("source ledger assets must be a non-empty list.")

    assets: list[ElectricitySourceAsset] = []
    for index, raw in enumerate(raw_assets):
        if not isinstance(raw, dict):
            raise TypeError(f"source ledger asset {index} must be an object.")
        unknown = set(raw) - _INPUT_FIELDS - {"auction_time_model_input_allowed"}
        missing = _INPUT_FIELDS - set(raw)
        if unknown:
            raise ValueError(f"source ledger asset {index} has unknown fields: {sorted(unknown)}.")
        if missing:
            raise ValueError(f"source ledger asset {index} is missing fields: {sorted(missing)}.")

        kwargs = {field: raw[field] for field in _INPUT_FIELDS}
        asset = ElectricitySourceAsset(**kwargs)  # type: ignore[arg-type]
        declared_allowed = raw.get("auction_time_model_input_allowed")
        if declared_allowed is not None and declared_allowed is not asset.auction_time_model_input_allowed:
            raise ValueError(
                f"source ledger asset {asset.asset_id!r} has inconsistent "
                "auction_time_model_input_allowed."
            )
        assets.append(asset)

    result = tuple(assets)
    validate_source_ledger(result)
    return result
