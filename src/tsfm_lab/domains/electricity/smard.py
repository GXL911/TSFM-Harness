from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd

from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    ElectricityMarketScope,
    market_calendar,
)

_SMARD_START_COLUMN = "Start date"
_SMARD_END_COLUMN = "End date"
_SMARD_DE_LU_PRICE_COLUMN = "Germany/Luxembourg [€/MWh] Original resolutions"
_SMARD_PRESENTATION_MINUTES = 15
_REQUIRED_COLUMNS = (
    _SMARD_START_COLUMN,
    _SMARD_END_COLUMN,
    _SMARD_DE_LU_PRICE_COLUMN,
)
_TIMESTAMP_RE = re.compile(
    r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
    r"([1-9]|[12][0-9]|3[01]), ([0-9]{4}) "
    r"([1-9]|1[0-2]):([0-5][0-9]) (AM|PM)$"
)
_MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}


@dataclass(frozen=True)
class SmardDayAheadPriceEvidence:
    raw_sha256: str
    raw_byte_size: int
    raw_row_count: int
    canonical_row_count: int
    source_start_label: str
    source_end_label: str
    h60_presentation_rows: int
    h60_native_periods: int
    m15_presentation_rows: int
    m15_native_periods: int

    def to_dict(self) -> dict[str, object]:
        return {
            "raw_sha256": self.raw_sha256,
            "raw_byte_size": self.raw_byte_size,
            "raw_row_count": self.raw_row_count,
            "canonical_row_count": self.canonical_row_count,
            "source_start_label": self.source_start_label,
            "source_end_label": self.source_end_label,
            "h60_presentation_rows": self.h60_presentation_rows,
            "h60_native_periods": self.h60_native_periods,
            "m15_presentation_rows": self.m15_presentation_rows,
            "m15_native_periods": self.m15_native_periods,
        }


def _parse_smard_label(value: str, *, field_name: str, row_number: int) -> datetime:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} at row {row_number} must be a string.")
    match = _TIMESTAMP_RE.fullmatch(value.strip())
    if match is None:
        raise ValueError(
            f"{field_name} at row {row_number} does not match the expected "
            "SMARD English wall-clock timestamp grammar."
        )

    month_name, day, year, hour, minute, meridiem = match.groups()
    hour_number = int(hour)
    if meridiem == "AM":
        hour_number = 0 if hour_number == 12 else hour_number
    else:
        hour_number = 12 if hour_number == 12 else hour_number + 12

    try:
        return datetime(
            year=int(year),
            month=_MONTHS[month_name],
            day=int(day),
            hour=hour_number,
            minute=int(minute),
        )
    except ValueError as exc:
        raise ValueError(
            f"{field_name} at row {row_number} is not a valid calendar timestamp."
        ) from exc


def _parse_price(value: str, *, row_number: int) -> Decimal:
    if not isinstance(value, str):
        raise TypeError(f"day-ahead price at row {row_number} must be a string.")
    normalized = value.strip()
    if not normalized or normalized == "-":
        raise ValueError(f"day-ahead price at row {row_number} is missing.")
    try:
        price = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError(
            f"day-ahead price at row {row_number} is not numeric: {value!r}."
        ) from exc
    if not price.is_finite():
        raise ValueError(f"day-ahead price at row {row_number} must be finite.")
    return price


def _read_smard_export(path: Path) -> tuple[bytes, pd.DataFrame]:
    raw = path.read_bytes()
    if not raw:
        raise ValueError("SMARD export must not be empty.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("SMARD export must be UTF-8/UTF-8-SIG text.") from exc

    reader = csv.reader(io.StringIO(text), delimiter=";")
    try:
        header = next(reader)
    except StopIteration as exc:
        raise ValueError("SMARD export must contain a header row.") from exc

    for column in _REQUIRED_COLUMNS:
        count = header.count(column)
        if count != 1:
            raise ValueError(
                f"SMARD export must contain required column {column!r} exactly once; "
                f"found {count}."
            )

    try:
        frame = pd.read_csv(
            io.StringIO(text),
            sep=";",
            dtype=str,
            keep_default_na=False,
        )
    except Exception as exc:
        raise ValueError("SMARD export could not be parsed as semicolon-delimited CSV.") from exc

    if frame.empty:
        raise ValueError("SMARD export must contain at least one data row.")
    return raw, frame


def _physical_presentation_calendar(
    scope: ElectricityMarketScope,
    *,
    start_delivery_day: str,
    end_delivery_day: str,
) -> pd.DataFrame:
    native = market_calendar(
        scope,
        start_delivery_day=start_delivery_day,
        end_delivery_day=end_delivery_day,
    )

    records: list[dict[str, object]] = []
    presentation_step = pd.Timedelta(minutes=_SMARD_PRESENTATION_MINUTES)
    for native_index, row in native.iterrows():
        mtu_minutes = int(row["mtu_minutes"])
        if mtu_minutes not in {15, 60}:
            raise ValueError(
                f"SMARD DE-LU normalizer supports only 15- or 60-minute native MTUs; "
                f"found {mtu_minutes}."
            )
        if mtu_minutes % _SMARD_PRESENTATION_MINUTES != 0:
            raise ValueError("native MTU must be divisible by 15 presentation minutes.")

        presentation_count = mtu_minutes // _SMARD_PRESENTATION_MINUTES
        for presentation_index in range(presentation_count):
            physical_start_utc = (
                pd.Timestamp(row["delivery_start_utc"])
                + presentation_index * presentation_step
            )
            physical_start_local = physical_start_utc.tz_convert(scope.market_timezone)
            records.append(
                {
                    "_native_index": int(native_index),
                    "_presentation_index": presentation_index,
                    "_source_start_naive": physical_start_local.tz_localize(None),
                    "scope_id": row["scope_id"],
                    "bidding_zone": row["bidding_zone"],
                    "delivery_start_utc": row["delivery_start_utc"],
                    "delivery_end_utc": row["delivery_end_utc"],
                    "delivery_day": row["delivery_day"],
                    "period_index": int(row["period_index"]),
                    "regime_id": row["regime_id"],
                    "mtu_minutes": mtu_minutes,
                }
            )

    result = pd.DataFrame.from_records(records)
    if result.empty:
        raise RuntimeError("SMARD presentation calendar unexpectedly produced no rows.")
    return result


def _match_source_sequence(
    source_starts: tuple[datetime, ...],
    presentation: pd.DataFrame,
) -> pd.DataFrame:
    labels = presentation["_source_start_naive"].to_numpy(dtype="datetime64[ns]")
    source = pd.to_datetime(list(source_starts)).to_numpy(dtype="datetime64[ns]")
    candidates = [
        index for index, value in enumerate(labels) if value == source[0]
    ]

    matches: list[int] = []
    for start_index in candidates:
        end_index = start_index + len(source)
        if end_index > len(labels):
            continue
        if (labels[start_index:end_index] == source).all():
            matches.append(start_index)

    if not matches:
        raise ValueError(
            "SMARD Start-date sequence does not match the authoritative "
            "Europe/Berlin physical presentation calendar; source rows may contain "
            "a gap, duplicate, reorder, or unsupported timestamp."
        )
    if len(matches) > 1:
        raise ValueError(
            "SMARD Start-date sequence is physically ambiguous under Europe/Berlin; "
            "the slice does not contain enough context to distinguish DST folds."
        )

    start_index = matches[0]
    return presentation.iloc[start_index : start_index + len(source)].reset_index(drop=True)


def normalize_smard_day_ahead_prices(
    path: str | Path,
    *,
    scope: ElectricityMarketScope = DE_LU_DAY_AHEAD_SCOPE,
) -> tuple[pd.DataFrame, SmardDayAheadPriceEvidence]:
    """Normalize one official SMARD quarter-hour export to regime-native DE-LU MTUs.

    SMARD Start/End fields are wall-clock presentation labels. Physical time is
    owned by the authoritative market calendar. ``End date`` is therefore
    validated only as ``Start date + 15 minutes`` in naive wall-clock label
    space; it is never localized independently to derive a physical endpoint.

    In the historical H60 regime, four quarter-hour presentation rows must map
    to one authoritative hourly MTU and must carry exactly the same DE-LU price.
    In the M15 regime, each presentation row maps one-to-one to one native MTU.
    """
    if not isinstance(scope, ElectricityMarketScope):
        raise TypeError("scope must be an ElectricityMarketScope.")

    raw_path = Path(path)
    if not raw_path.is_file():
        raise FileNotFoundError(f"SMARD export does not exist: {raw_path}")

    raw, source = _read_smard_export(raw_path)
    starts: list[datetime] = []
    prices: list[Decimal] = []

    for zero_index, row in source.iterrows():
        row_number = int(zero_index) + 2
        start = _parse_smard_label(
            row[_SMARD_START_COLUMN],
            field_name=_SMARD_START_COLUMN,
            row_number=row_number,
        )
        end = _parse_smard_label(
            row[_SMARD_END_COLUMN],
            field_name=_SMARD_END_COLUMN,
            row_number=row_number,
        )
        expected_end = start + pd.Timedelta(minutes=_SMARD_PRESENTATION_MINUTES)
        if pd.Timestamp(end) != pd.Timestamp(expected_end):
            raise ValueError(
                f"SMARD End date at row {row_number} must equal Start date + "
                "15 minutes in wall-clock label space."
            )
        starts.append(start)
        prices.append(
            _parse_price(
                row[_SMARD_DE_LU_PRICE_COLUMN],
                row_number=row_number,
            )
        )

    first_day = starts[0].date().isoformat()
    last_day = starts[-1].date().isoformat()
    presentation = _physical_presentation_calendar(
        scope,
        start_delivery_day=first_day,
        end_delivery_day=last_day,
    )
    mapped = _match_source_sequence(tuple(starts), presentation)
    mapped["_price_decimal"] = prices

    records: list[dict[str, object]] = []
    for _, group in mapped.groupby("_native_index", sort=False):
        mtu_minutes = int(group["mtu_minutes"].iloc[0])
        expected_rows = mtu_minutes // _SMARD_PRESENTATION_MINUTES
        if len(group) != expected_rows:
            raise ValueError(
                "SMARD export begins or ends inside a native market MTU; "
                f"expected {expected_rows} presentation rows for {mtu_minutes}-minute "
                f"MTU but found {len(group)}."
            )

        values = tuple(group["_price_decimal"])
        if mtu_minutes == 60 and len(set(values)) != 1:
            raise ValueError(
                "SMARD H60 presentation rows disagree within one native hourly MTU; "
                "refusing to average or silently choose one value."
            )
        if mtu_minutes == 15 and len(values) != 1:
            raise RuntimeError("M15 native MTU must map one-to-one to one source row.")

        first = group.iloc[0]
        records.append(
            {
                "scope_id": first["scope_id"],
                "bidding_zone": first["bidding_zone"],
                "delivery_start_utc": first["delivery_start_utc"],
                "delivery_end_utc": first["delivery_end_utc"],
                "delivery_day": first["delivery_day"],
                "period_index": int(first["period_index"]),
                "regime_id": first["regime_id"],
                "mtu_minutes": mtu_minutes,
                "day_ahead_price": float(values[0]),
            }
        )

    normalized = pd.DataFrame.from_records(records)
    if normalized.empty:
        raise RuntimeError("SMARD normalization unexpectedly produced no native MTUs.")
    if not normalized["delivery_start_utc"].is_monotonic_increasing:
        raise RuntimeError("normalized SMARD MTUs are not ordered in physical UTC time.")
    if not normalized["delivery_start_utc"].is_unique:
        raise RuntimeError("normalized SMARD MTUs contain duplicate physical UTC starts.")

    h60_rows = int((mapped["mtu_minutes"] == 60).sum())
    m15_rows = int((mapped["mtu_minutes"] == 15).sum())
    evidence = SmardDayAheadPriceEvidence(
        raw_sha256=hashlib.sha256(raw).hexdigest(),
        raw_byte_size=len(raw),
        raw_row_count=len(source),
        canonical_row_count=len(normalized),
        source_start_label=source[_SMARD_START_COLUMN].iloc[0],
        source_end_label=source[_SMARD_END_COLUMN].iloc[-1],
        h60_presentation_rows=h60_rows,
        h60_native_periods=int((normalized["mtu_minutes"] == 60).sum()),
        m15_presentation_rows=m15_rows,
        m15_native_periods=int((normalized["mtu_minutes"] == 15).sum()),
    )
    return normalized, evidence
