from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd

from tsfm_lab.domains.electricity.decision import ElectricityDayAheadDecision


def _parse_delivery_day(value: str | date) -> date:
    if isinstance(value, datetime):
        raise TypeError("delivery_day must be a date or ISO date string, not datetime.")
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise TypeError("delivery_day must be a date or ISO date string.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("delivery_day must be an ISO calendar date YYYY-MM-DD.") from exc


def _parse_local_clock(value: str) -> time:
    if not isinstance(value, str):
        raise TypeError("decision_cutoff_local_time must be an HH:MM string.")
    try:
        parsed = time.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("decision_cutoff_local_time must be an HH:MM string.") from exc
    if parsed.tzinfo is not None or parsed.second or parsed.microsecond:
        raise ValueError(
            "decision_cutoff_local_time must be a minute-resolution local clock time."
        )
    return parsed


@dataclass(frozen=True)
class ElectricityMarketRegime:
    """One contiguous market-time-unit regime for a bidding-zone scope."""

    regime_id: str
    start_delivery_day: str
    end_delivery_day: str | None
    mtu_minutes: int

    def __post_init__(self) -> None:
        if not isinstance(self.regime_id, str) or not self.regime_id.strip():
            raise ValueError("regime_id must be a non-empty string.")
        object.__setattr__(self, "regime_id", self.regime_id.strip())

        start = _parse_delivery_day(self.start_delivery_day)
        object.__setattr__(self, "start_delivery_day", start.isoformat())
        if self.end_delivery_day is not None:
            end = _parse_delivery_day(self.end_delivery_day)
            if end < start:
                raise ValueError("end_delivery_day must not precede start_delivery_day.")
            object.__setattr__(self, "end_delivery_day", end.isoformat())

        if type(self.mtu_minutes) is not int or self.mtu_minutes <= 0:
            raise ValueError("mtu_minutes must be a positive integer.")
        if 1440 % self.mtu_minutes != 0:
            raise ValueError("mtu_minutes must divide a normal 24-hour day exactly.")

    @property
    def start_day(self) -> date:
        return date.fromisoformat(self.start_delivery_day)

    @property
    def end_day(self) -> date | None:
        if self.end_delivery_day is None:
            return None
        return date.fromisoformat(self.end_delivery_day)

    def contains(self, delivery_day: date) -> bool:
        return delivery_day >= self.start_day and (
            self.end_day is None or delivery_day <= self.end_day
        )


@dataclass(frozen=True)
class ElectricityMarketScope:
    """Narrow research scope for one electricity day-ahead market."""

    scope_id: str
    bidding_zone: str
    market_timezone: str
    auction_name: str
    target_feature: str
    target_unit: str
    decision_cutoff_local_time: str
    regimes: tuple[ElectricityMarketRegime, ...]

    def __post_init__(self) -> None:
        for label in (
            "scope_id",
            "bidding_zone",
            "market_timezone",
            "auction_name",
            "target_feature",
            "target_unit",
        ):
            raw = getattr(self, label)
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError(f"{label} must be a non-empty string.")
            object.__setattr__(self, label, raw.strip())

        try:
            ZoneInfo(self.market_timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown market_timezone: {self.market_timezone!r}.") from exc

        _parse_local_clock(self.decision_cutoff_local_time)
        if not isinstance(self.regimes, tuple) or not self.regimes:
            raise ValueError("regimes must be a non-empty tuple.")
        if not all(isinstance(item, ElectricityMarketRegime) for item in self.regimes):
            raise TypeError("regimes must contain ElectricityMarketRegime values.")

        ordered = tuple(sorted(self.regimes, key=lambda item: item.start_day))
        if ordered != self.regimes:
            raise ValueError("regimes must be sorted by start_delivery_day.")
        if len({item.regime_id for item in self.regimes}) != len(self.regimes):
            raise ValueError("regime_id values must be unique within a market scope.")

        for index, regime in enumerate(self.regimes[:-1]):
            if regime.end_day is None:
                raise ValueError("only the final regime may be open-ended.")
            next_regime = self.regimes[index + 1]
            assert regime.end_day is not None
            if next_regime.start_day != regime.end_day + timedelta(days=1):
                raise ValueError("market regimes must be contiguous without gaps or overlaps.")

    @property
    def first_delivery_day(self) -> date:
        return self.regimes[0].start_day


DE_LU_DAY_AHEAD_SCOPE = ElectricityMarketScope(
    scope_id="de_lu_day_ahead",
    bidding_zone="DE-LU",
    market_timezone="Europe/Berlin",
    auction_name="SDAC",
    target_feature="day_ahead_price",
    target_unit="EUR/MWh",
    decision_cutoff_local_time="12:00",
    regimes=(
        ElectricityMarketRegime(
            regime_id="de_lu_sdac_h60",
            start_delivery_day="2018-10-01",
            end_delivery_day="2025-09-30",
            mtu_minutes=60,
        ),
        ElectricityMarketRegime(
            regime_id="de_lu_sdac_m15",
            start_delivery_day="2025-10-01",
            end_delivery_day=None,
            mtu_minutes=15,
        ),
    ),
)


def market_regime_for_delivery_day(
    scope: ElectricityMarketScope,
    delivery_day: str | date,
) -> ElectricityMarketRegime:
    """Resolve the exact market regime for one local delivery day."""

    if not isinstance(scope, ElectricityMarketScope):
        raise TypeError("scope must be an ElectricityMarketScope.")
    day = _parse_delivery_day(delivery_day)
    for regime in scope.regimes:
        if regime.contains(day):
            return regime
    if day < scope.first_delivery_day:
        raise ValueError(
            f"delivery day {day.isoformat()} predates scope start "
            f"{scope.first_delivery_day.isoformat()}."
        )
    raise ValueError(f"no market regime covers delivery day {day.isoformat()}.")


def day_ahead_decision_for_delivery_day(
    scope: ElectricityMarketScope,
    delivery_day: str | date,
) -> ElectricityDayAheadDecision:
    """Build the canonical D-1 day-ahead decision boundary for one market day."""

    if not isinstance(scope, ElectricityMarketScope):
        raise TypeError("scope must be an ElectricityMarketScope.")
    day = _parse_delivery_day(delivery_day)
    market_regime_for_delivery_day(scope, day)

    cutoff_clock = _parse_local_clock(scope.decision_cutoff_local_time)
    cutoff_day = day - timedelta(days=1)
    cutoff_local = pd.Timestamp(
        datetime.combine(cutoff_day, cutoff_clock),
        tz=ZoneInfo(scope.market_timezone),
    )
    return ElectricityDayAheadDecision.from_cutoff(
        bidding_zone=scope.bidding_zone,
        delivery_day=day,
        market_timezone=scope.market_timezone,
        information_cutoff=cutoff_local,
    )


def delivery_day_calendar(
    scope: ElectricityMarketScope,
    delivery_day: str | date,
) -> pd.DataFrame:
    """Compile one local delivery day into its ordered physical MTUs.

    The number of rows is derived from the timezone-aware interval between local
    midnights. It is therefore 23/24/25 for the hourly regime and 92/96/100 for
    the 15-minute regime around European daylight-saving transitions without
    hard-coding those counts.
    """

    if not isinstance(scope, ElectricityMarketScope):
        raise TypeError("scope must be an ElectricityMarketScope.")
    day = _parse_delivery_day(delivery_day)
    regime = market_regime_for_delivery_day(scope, day)
    timezone = ZoneInfo(scope.market_timezone)
    decision = day_ahead_decision_for_delivery_day(scope, day)

    start_local = pd.Timestamp(datetime.combine(day, time.min), tz=timezone)
    end_local = pd.Timestamp(
        datetime.combine(day + timedelta(days=1), time.min),
        tz=timezone,
    )
    starts = pd.date_range(
        start=start_local,
        end=end_local,
        freq=f"{regime.mtu_minutes}min",
        inclusive="left",
    )
    step = pd.Timedelta(minutes=regime.mtu_minutes)

    records: list[dict[str, object]] = []
    for period_index, period_start_local in enumerate(starts, start=1):
        period_end_local = period_start_local + step
        records.append(
            {
                "scope_id": scope.scope_id,
                "bidding_zone": scope.bidding_zone,
                "auction_name": scope.auction_name,
                "delivery_day": day.isoformat(),
                "regime_id": regime.regime_id,
                "mtu_minutes": regime.mtu_minutes,
                "market_timezone": scope.market_timezone,
                "target_feature": scope.target_feature,
                "target_unit": scope.target_unit,
                "period_index": period_index,
                "delivery_start_utc": period_start_local.tz_convert("UTC"),
                "delivery_end_utc": period_end_local.tz_convert("UTC"),
                "delivery_start_local": period_start_local.isoformat(),
                "delivery_end_local": period_end_local.isoformat(),
                "utc_offset_minutes": int(
                    period_start_local.utcoffset().total_seconds() // 60
                ),
                "information_cutoff_utc": decision.information_cutoff,
                "information_cutoff_local": decision.information_cutoff.tz_convert(
                    timezone
                ).isoformat(),
            }
        )

    result = pd.DataFrame.from_records(records)
    if result.empty:
        raise RuntimeError("delivery-day calendar unexpectedly produced no periods.")
    expected_delta = pd.Timedelta(minutes=regime.mtu_minutes)
    deltas = result["delivery_start_utc"].diff().iloc[1:]
    if not deltas.empty and not bool((deltas == expected_delta).all()):
        raise RuntimeError("delivery-day calendar is not contiguous in UTC.")
    return result


def market_calendar(
    scope: ElectricityMarketScope,
    *,
    start_delivery_day: str | date,
    end_delivery_day: str | date,
) -> pd.DataFrame:
    """Compile an inclusive range of local delivery days into one MTU table."""

    start = _parse_delivery_day(start_delivery_day)
    end = _parse_delivery_day(end_delivery_day)
    if end < start:
        raise ValueError("end_delivery_day must not precede start_delivery_day.")

    frames: list[pd.DataFrame] = []
    day = start
    while day <= end:
        frames.append(delivery_day_calendar(scope, day))
        day += timedelta(days=1)
    return pd.concat(frames, ignore_index=True)
