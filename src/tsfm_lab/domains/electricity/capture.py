from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from tsfm_lab._internal.canonical import fingerprint_json, validate_sha256_hex
from tsfm_lab.domains.electricity.source import ElectricitySourceAsset


@dataclass(frozen=True)
class RawCaptureRecord:
    """Provenance for one externally acquired raw electricity artifact.

    The record does not normalize or interpret the file. It only binds source
    contract, acquisition intent, immutable bytes, and observed coarse coverage.
    """

    asset_id: str
    captured_at_utc: str
    requested_start_delivery_day: str
    requested_end_delivery_day: str
    source_reference: str
    raw_filename: str
    raw_sha256: str
    raw_byte_size: int
    observed_coverage_start: str | None = None
    observed_coverage_end: str | None = None
    observed_resolution: str | None = None
    acquisition_method: str = "official_export"

    def __post_init__(self) -> None:
        for label in ("asset_id", "source_reference", "raw_filename", "acquisition_method"):
            value = getattr(self, label)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, value.strip())

        if Path(self.raw_filename).name != self.raw_filename:
            raise ValueError("raw_filename must be a basename without directory components.")

        captured = _parse_utc_instant(self.captured_at_utc)
        object.__setattr__(self, "captured_at_utc", captured.isoformat().replace("+00:00", "Z"))

        start = _parse_day(self.requested_start_delivery_day, label="requested_start_delivery_day")
        end = _parse_day(self.requested_end_delivery_day, label="requested_end_delivery_day")
        if end < start:
            raise ValueError("requested_end_delivery_day must not precede requested_start_delivery_day.")
        object.__setattr__(self, "requested_start_delivery_day", start.isoformat())
        object.__setattr__(self, "requested_end_delivery_day", end.isoformat())

        validate_sha256_hex(self.raw_sha256, label="raw_sha256")
        object.__setattr__(self, "raw_sha256", self.raw_sha256.lower())
        if type(self.raw_byte_size) is not int or self.raw_byte_size < 1:
            raise ValueError("raw_byte_size must be a positive integer.")

        for label in ("observed_coverage_start", "observed_coverage_end", "observed_resolution"):
            value = getattr(self, label)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{label} must be None or a non-empty string.")
            if isinstance(value, str):
                object.__setattr__(self, label, value.strip())

    @property
    def capture_id(self) -> str:
        return fingerprint_json(self.identity_payload())

    def identity_payload(self) -> dict[str, object]:
        return {
            "asset_id": self.asset_id,
            "captured_at_utc": self.captured_at_utc,
            "requested_start_delivery_day": self.requested_start_delivery_day,
            "requested_end_delivery_day": self.requested_end_delivery_day,
            "source_reference": self.source_reference,
            "raw_filename": self.raw_filename,
            "raw_sha256": self.raw_sha256,
            "raw_byte_size": self.raw_byte_size,
            "observed_coverage_start": self.observed_coverage_start,
            "observed_coverage_end": self.observed_coverage_end,
            "observed_resolution": self.observed_resolution,
            "acquisition_method": self.acquisition_method,
        }

    def to_dict(self) -> dict[str, object]:
        return {"capture_id": self.capture_id, **self.identity_payload()}



def _parse_day(value: str, *, label: str) -> date:
    if not isinstance(value, str):
        raise TypeError(f"{label} must be an ISO date string.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label} must be an ISO date YYYY-MM-DD.") from exc



def _parse_utc_instant(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("captured_at_utc must be a non-empty ISO timestamp.")
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError("captured_at_utc must be an ISO timestamp.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("captured_at_utc must be timezone-aware.")
    if parsed.utcoffset().total_seconds() != 0:
        raise ValueError("captured_at_utc must be expressed in UTC.")
    return parsed.astimezone(timezone.utc)



def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()



def record_raw_capture(
    path: str | Path,
    *,
    source_asset: ElectricitySourceAsset,
    captured_at_utc: str,
    requested_start_delivery_day: str,
    requested_end_delivery_day: str,
    source_reference: str,
    observed_coverage_start: str | None = None,
    observed_coverage_end: str | None = None,
    observed_resolution: str | None = None,
    acquisition_method: str = "official_export",
) -> RawCaptureRecord:
    """Hash one already-acquired raw file and bind it to a declared source asset."""

    if not isinstance(source_asset, ElectricitySourceAsset):
        raise TypeError("source_asset must be an ElectricitySourceAsset.")
    raw_path = Path(path)
    if not raw_path.is_file():
        raise FileNotFoundError(f"raw capture file does not exist: {raw_path}")

    start = _parse_day(requested_start_delivery_day, label="requested_start_delivery_day")
    if source_asset.first_supported_delivery_day is not None:
        minimum = date.fromisoformat(source_asset.first_supported_delivery_day)
        if start < minimum:
            raise ValueError(
                f"requested capture predates source asset support start {minimum.isoformat()}."
            )

    byte_size = raw_path.stat().st_size
    if byte_size < 1:
        raise ValueError("raw capture file must not be empty.")

    return RawCaptureRecord(
        asset_id=source_asset.asset_id,
        captured_at_utc=captured_at_utc,
        requested_start_delivery_day=requested_start_delivery_day,
        requested_end_delivery_day=requested_end_delivery_day,
        source_reference=source_reference,
        raw_filename=raw_path.name,
        raw_sha256=_sha256_file(raw_path),
        raw_byte_size=byte_size,
        observed_coverage_start=observed_coverage_start,
        observed_coverage_end=observed_coverage_end,
        observed_resolution=observed_resolution,
        acquisition_method=acquisition_method,
    )



def raw_capture_record_from_dict(payload: dict[str, Any]) -> RawCaptureRecord:
    if not isinstance(payload, dict):
        raise TypeError("raw capture payload must be a dict.")
    expected = {
        "capture_id",
        "asset_id",
        "captured_at_utc",
        "requested_start_delivery_day",
        "requested_end_delivery_day",
        "source_reference",
        "raw_filename",
        "raw_sha256",
        "raw_byte_size",
        "observed_coverage_start",
        "observed_coverage_end",
        "observed_resolution",
        "acquisition_method",
    }
    if set(payload) != expected:
        missing = sorted(expected - set(payload))
        extra = sorted(set(payload) - expected)
        raise ValueError(f"raw capture payload fields mismatch; missing={missing}, extra={extra}.")

    record = RawCaptureRecord(
        asset_id=payload["asset_id"],
        captured_at_utc=payload["captured_at_utc"],
        requested_start_delivery_day=payload["requested_start_delivery_day"],
        requested_end_delivery_day=payload["requested_end_delivery_day"],
        source_reference=payload["source_reference"],
        raw_filename=payload["raw_filename"],
        raw_sha256=payload["raw_sha256"],
        raw_byte_size=payload["raw_byte_size"],
        observed_coverage_start=payload["observed_coverage_start"],
        observed_coverage_end=payload["observed_coverage_end"],
        observed_resolution=payload["observed_resolution"],
        acquisition_method=payload["acquisition_method"],
    )
    if payload["capture_id"] != record.capture_id:
        raise ValueError("raw capture capture_id does not match canonical record contents.")
    return record
