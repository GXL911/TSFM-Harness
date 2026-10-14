from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import fingerprint_json

_REQUIRED_SNAPSHOT_COLUMNS = (
    "bidding_zone",
    "feature",
    "valid_time",
    "as_of",
    "value",
    "source_revision",
)


def _as_aware_timestamp(value: object, *, label: str) -> pd.Timestamp:
    try:
        timestamp = pd.Timestamp(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a valid timestamp.") from exc
    if pd.isna(timestamp):
        raise ValueError(f"{label} must not be missing.")
    if timestamp.tzinfo is None:
        raise ValueError(f"{label} must be timezone-aware.")
    return timestamp


def _utc_iso(value: object, *, label: str) -> str:
    return _as_aware_timestamp(value, label=label).tz_convert("UTC").isoformat()


def _require_snapshot_columns(snapshots: pd.DataFrame) -> None:
    missing_columns = sorted(set(_REQUIRED_SNAPSHOT_COLUMNS) - set(snapshots.columns))
    if missing_columns:
        raise ValueError(f"snapshot table is missing required columns: {missing_columns}.")


@dataclass(frozen=True)
class ElectricityDayAheadDecision:
    """Electricity-market decision boundary independent of target delivery start."""

    bidding_zone: str
    delivery_day: str
    market_timezone: str
    information_cutoff_utc: str
    schema_version: int = 1

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ValueError("day-ahead decision schema_version must be 1.")
        if not isinstance(self.bidding_zone, str) or not self.bidding_zone.strip():
            raise ValueError("bidding_zone must be a non-empty string.")
        object.__setattr__(self, "bidding_zone", self.bidding_zone.strip())
        if not isinstance(self.market_timezone, str) or not self.market_timezone.strip():
            raise ValueError("market_timezone must be a non-empty string.")
        timezone_name = self.market_timezone.strip()
        try:
            ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown market_timezone: {timezone_name!r}.") from exc
        object.__setattr__(self, "market_timezone", timezone_name)

        try:
            delivery_day = date.fromisoformat(str(self.delivery_day))
        except ValueError as exc:
            raise ValueError("delivery_day must be an ISO calendar date YYYY-MM-DD.") from exc
        object.__setattr__(self, "delivery_day", delivery_day.isoformat())
        object.__setattr__(
            self,
            "information_cutoff_utc",
            _utc_iso(self.information_cutoff_utc, label="information_cutoff_utc"),
        )

        cutoff_local = self.information_cutoff.tz_convert(ZoneInfo(timezone_name))
        if cutoff_local.date() >= delivery_day:
            raise ValueError(
                "day-ahead information cutoff must occur before the local delivery day."
            )

    @classmethod
    def from_cutoff(
        cls,
        *,
        bidding_zone: str,
        delivery_day: str | date,
        market_timezone: str,
        information_cutoff: object,
    ) -> ElectricityDayAheadDecision:
        return cls(
            bidding_zone=bidding_zone,
            delivery_day=str(delivery_day),
            market_timezone=market_timezone,
            information_cutoff_utc=_utc_iso(
                information_cutoff,
                label="information_cutoff",
            ),
        )

    @property
    def information_cutoff(self) -> pd.Timestamp:
        return pd.Timestamp(self.information_cutoff_utc)

    def identity_payload(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "bidding_zone": self.bidding_zone,
            "delivery_day": self.delivery_day,
            "market_timezone": self.market_timezone,
            "information_cutoff_utc": self.information_cutoff_utc,
        }

    def fingerprint(self) -> str:
        return fingerprint_json(self.identity_payload())


@dataclass(frozen=True)
class SelectedFeatureSnapshot:
    """One future-feature revision proven available at the decision cutoff."""

    bidding_zone: str
    feature: str
    valid_time_utc: str
    as_of_utc: str
    value: float
    source_revision: str

    def __post_init__(self) -> None:
        for label in ("bidding_zone", "feature", "source_revision"):
            raw = getattr(self, label)
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, raw.strip())
        object.__setattr__(
            self,
            "valid_time_utc",
            _utc_iso(self.valid_time_utc, label="valid_time_utc"),
        )
        object.__setattr__(
            self,
            "as_of_utc",
            _utc_iso(self.as_of_utc, label="as_of_utc"),
        )
        number = float(self.value)
        if not np.isfinite(number):
            raise ValueError("snapshot value must be finite.")
        object.__setattr__(self, "value", number)

    @property
    def valid_time(self) -> pd.Timestamp:
        return pd.Timestamp(self.valid_time_utc)

    @property
    def as_of(self) -> pd.Timestamp:
        return pd.Timestamp(self.as_of_utc)

    def to_dict(self) -> dict[str, object]:
        return {
            "bidding_zone": self.bidding_zone,
            "feature": self.feature,
            "valid_time_utc": self.valid_time_utc,
            "as_of_utc": self.as_of_utc,
            "value": self.value,
            "source_revision": self.source_revision,
        }


def electricity_snapshot_archive_fingerprint(snapshots: pd.DataFrame) -> str:
    """Fingerprint the logical historical revision archive independent of row order."""

    if not isinstance(snapshots, pd.DataFrame):
        raise TypeError("snapshots must be a pandas DataFrame.")
    _require_snapshot_columns(snapshots)
    records: list[dict[str, object]] = []
    for row in snapshots.loc[:, list(_REQUIRED_SNAPSHOT_COLUMNS)].itertuples(
        index=False,
        name=None,
    ):
        bidding_zone, feature, valid_time, as_of, value, source_revision = row
        for label, raw in (
            ("bidding_zone", bidding_zone),
            ("feature", feature),
            ("source_revision", source_revision),
        ):
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(f"snapshot {label} must be a non-empty string.")
        number = float(value)
        if not np.isfinite(number):
            raise ValueError("snapshot value must be finite.")
        records.append(
            {
                "bidding_zone": bidding_zone.strip(),
                "feature": feature.strip(),
                "valid_time_utc": _utc_iso(valid_time, label="snapshot valid_time"),
                "as_of_utc": _utc_iso(as_of, label="snapshot as_of"),
                "value_hex": number.hex(),
                "source_revision": source_revision.strip(),
            }
        )
    records.sort(
        key=lambda item: (
            str(item["bidding_zone"]),
            str(item["feature"]),
            str(item["valid_time_utc"]),
            str(item["as_of_utc"]),
            str(item["source_revision"]),
            str(item["value_hex"]),
        )
    )
    return fingerprint_json({"schema_version": 1, "records": records})


def _normalize_feature_names(feature_names: Iterable[str]) -> tuple[str, ...]:
    result = tuple(feature_names)
    if not result or not all(isinstance(name, str) and name.strip() for name in result):
        raise ValueError("feature_names must contain non-empty strings.")
    result = tuple(name.strip() for name in result)
    if len(result) != len(set(result)):
        raise ValueError("feature_names must not contain duplicates.")
    return result


def _normalize_valid_times(valid_times: Iterable[object]) -> tuple[pd.Timestamp, ...]:
    result = tuple(
        _as_aware_timestamp(value, label="valid_time").tz_convert("UTC")
        for value in valid_times
    )
    if not result:
        raise ValueError("valid_times must not be empty.")
    if len(result) != len(set(result)):
        raise ValueError("valid_times must not contain duplicate instants.")
    if tuple(sorted(result)) != result:
        raise ValueError("valid_times must be strictly increasing.")
    return result


def select_latest_feature_snapshots(
    snapshots: pd.DataFrame,
    decision: ElectricityDayAheadDecision,
    *,
    feature_names: Iterable[str],
    valid_times: Iterable[object],
) -> tuple[SelectedFeatureSnapshot, ...]:
    """Select the latest revision available no later than the decision cutoff."""

    if not isinstance(snapshots, pd.DataFrame):
        raise TypeError("snapshots must be a pandas DataFrame.")
    if not isinstance(decision, ElectricityDayAheadDecision):
        raise TypeError("decision must be an ElectricityDayAheadDecision.")
    _require_snapshot_columns(snapshots)

    features = _normalize_feature_names(feature_names)
    target_times = _normalize_valid_times(valid_times)
    cutoff = decision.information_cutoff

    working = snapshots.loc[
        snapshots["bidding_zone"].eq(decision.bidding_zone)
        & snapshots["feature"].isin(features)
    ].copy()
    if working.empty:
        raise ValueError("snapshot table contains no rows for the requested zone/features.")

    working["_valid_time_utc"] = [
        _as_aware_timestamp(value, label="snapshot valid_time").tz_convert("UTC")
        for value in working["valid_time"]
    ]
    working["_as_of_utc"] = [
        _as_aware_timestamp(value, label="snapshot as_of").tz_convert("UTC")
        for value in working["as_of"]
    ]
    working = working.loc[
        working["_valid_time_utc"].isin(target_times)
        & (working["_as_of_utc"] <= cutoff)
    ].copy()

    selected: list[SelectedFeatureSnapshot] = []
    for feature in features:
        for valid_time in target_times:
            candidates = working.loc[
                working["feature"].eq(feature)
                & working["_valid_time_utc"].eq(valid_time)
            ]
            if candidates.empty:
                raise ValueError(
                    "no cutoff-safe snapshot is available for "
                    f"feature={feature!r}, valid_time={valid_time.isoformat()!r}."
                )
            latest_as_of = candidates["_as_of_utc"].max()
            latest = candidates.loc[candidates["_as_of_utc"].eq(latest_as_of)]
            if len(latest) != 1:
                raise ValueError(
                    "latest cutoff-safe snapshot is ambiguous for "
                    f"feature={feature!r}, valid_time={valid_time.isoformat()!r}."
                )
            row = latest.iloc[0]
            selected.append(
                SelectedFeatureSnapshot(
                    bidding_zone=decision.bidding_zone,
                    feature=feature,
                    valid_time_utc=valid_time.isoformat(),
                    as_of_utc=latest_as_of.isoformat(),
                    value=row["value"],
                    source_revision=row["source_revision"],
                )
            )

    return tuple(selected)


def snapshot_selection_fingerprint(
    decision: ElectricityDayAheadDecision,
    selected: tuple[SelectedFeatureSnapshot, ...],
) -> str:
    """Fingerprint leakage evidence without replacing ForecastRequest identity."""

    if not isinstance(decision, ElectricityDayAheadDecision):
        raise TypeError("decision must be an ElectricityDayAheadDecision.")
    if not isinstance(selected, tuple) or not all(
        isinstance(item, SelectedFeatureSnapshot) for item in selected
    ):
        raise TypeError("selected must be a tuple of SelectedFeatureSnapshot objects.")
    return fingerprint_json(
        {
            "decision": decision.identity_payload(),
            "selected_snapshots": [item.to_dict() for item in selected],
        }
    )
