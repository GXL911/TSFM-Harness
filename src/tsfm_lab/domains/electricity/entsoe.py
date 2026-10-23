"""Strict admission of ENTSO-E A44 prices; keep native and hourly views separate."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab._internal.durable_io import atomic_write
from tsfm_lab.study.artifacts import read_json, write_json

ZONES = {"DE_LU": "10Y1001A1001A82H", "FR": "10YFR-RTE------C"}
START = pd.Timestamp("2025-10-01", tz="Europe/Berlin").tz_convert("UTC")
END = pd.Timestamp("2025-11-01", tz="Europe/Berlin").tz_convert("UTC")
ORIGINS = pd.date_range("2025-10-24", "2025-10-30", freq="D", tz="Europe/Berlin")


def protocol():
    return {
        "name": "entsoe-two-zone-october-2025-sdac",
        "zones": ZONES,
        "start_utc": START.isoformat(),
        "end_utc": END.isoformat(),
        "query": {"documentType": "A44", "contract_MarketAgreement.type": "A01"},
        "market": "SDAC; match standalone EntsoePandasClient.query_day_ahead_prices semantics",
        "zone_query": {
            "DE_LU": {"classificationSequence_AttributeInstanceComponent.position": 1},
            "FR": {},
        },
        "expected_resolution": "PT15M",
        "currency": "EUR",
        "unit": "MWH",
        "origins_utc": [t.tz_convert("UTC").isoformat() for t in ORIGINS],
        "context_physical_hours": 168,
        "horizon_physical_hours": 24,
        "information": "past prices and deterministic local calendar only",
        "history_availability": "retrospective latest-revision prices; historical publication vintages unverified",
        "comparison": "H versus F with identical history; native and hourly scores reported separately",
        "stop": "reject missing/duplicate/overlapping intervals, non-finite prices, other units/currency/resolution; no date/zone substitution",
        "limitations": [
            "Physical 24h horizon is not a full 25h local delivery day on the DST transition.",
            "No load/wind/PV forecast covariates without historical publication-vintage evidence.",
            "One month and seven paired origins per zone do not establish statistical significance or generality.",
            "Latest revised historical prices are not a proven auction-time backtest; pretraining overlap is unknown.",
        ],
    }


def freeze_protocol(output):
    path = Path(output) / "protocol.json"
    expected = protocol()
    if path.exists():
        if read_json(path) != expected:
            raise ValueError("saved ENTSO-E protocol differs; use a new output directory")
    else:
        write_json(path, expected)
    return expected


def parse_price_xml(data, zone):
    """A03 expansion decodes constant blocks; it does not fill a missing Period."""
    root = ET.fromstring(data)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    if root.tag != "Publication_MarketDocument" or root.findtext("type") != "A44":
        raise ValueError("response is not an A44 price publication")
    rows = []
    for series in root.findall("TimeSeries"):
        if (
            series.findtext("contract_MarketAgreement.type") != "A01"
            or series.findtext("auction.type") != "A01"
        ):
            raise ValueError("expected day-ahead implicit auction prices")
        sequence = series.findtext("classificationSequence_AttributeInstanceComponent.position")
        if (zone == "DE_LU" and sequence != "1") or (zone == "FR" and sequence not in {None, "1"}):
            raise ValueError(
                "expected SDAC sequence 1; mixed or secondary auction prices are not admitted"
            )
        if any(
            series.findtext(name) != ZONES[zone] for name in ("in_Domain.mRID", "out_Domain.mRID")
        ):
            raise ValueError("price response belongs to another bidding zone")
        if (
            series.findtext("currency_Unit.name") != "EUR"
            or series.findtext("price_Measure_Unit.name") != "MWH"
        ):
            raise ValueError("expected EUR/MWH prices")
        curve = series.findtext("curveType", "A01")
        if curve not in {"A01", "A03"}:
            raise ValueError("unsupported price curve type")
        for period in series.findall("Period"):
            resolution = period.findtext("resolution")
            if resolution not in {"PT15M", "PT30M", "PT60M"}:
                raise ValueError("unsupported price resolution")
            minutes = int(resolution[2:-1])
            start = pd.Timestamp(period.findtext("timeInterval/start"))
            end = pd.Timestamp(period.findtext("timeInterval/end"))
            if start.tzinfo is None or end.tzinfo is None:
                raise ValueError("price period must have a UTC offset")
            start, end = start.tz_convert("UTC"), end.tz_convert("UTC")
            slots = (end - start) / pd.Timedelta(minutes=minutes)
            if slots != int(slots) or slots <= 0 or slots > 100000:
                raise ValueError("invalid price period duration")
            points = [
                (int(p.findtext("position")), float(p.findtext("price.amount")))
                for p in period.findall("Point")
            ]
            positions = [p for p, _ in points]
            if (
                not positions
                or positions != sorted(set(positions))
                or positions[0] != 1
                or positions[-1] > slots
            ):
                raise ValueError("missing, duplicate or out-of-range price positions")
            if curve == "A01" and positions != list(range(1, int(slots) + 1)):
                raise ValueError("missing fixed-block prices")
            for index, (position, value) in enumerate(points):
                stop = (
                    (positions[index + 1] if index + 1 < len(points) else int(slots) + 1)
                    if curve == "A03"
                    else position + 1
                )
                for slot in range(position, stop):
                    timestamp = start + pd.Timedelta(minutes=minutes * (slot - 1))
                    rows.append(
                        {
                            "date": timestamp,
                            "end": timestamp + pd.Timedelta(minutes=minutes),
                            "price": value,
                            "resolution": resolution,
                            "curve": curve,
                        }
                    )
    if not rows:
        raise ValueError("price publication contains no intervals")
    return pd.DataFrame(rows)


def admit_prices(frames, zone, *, start=START, end=END):
    frame = pd.concat(frames, ignore_index=True).sort_values("date").reset_index(drop=True)
    outside = int(((frame["end"] <= start) | (frame["date"] >= end)).sum())
    frame = frame[(frame["end"] > start) & (frame["date"] < end)].reset_index(drop=True)
    if frame.empty or frame["date"].duplicated().any():
        raise ValueError("empty or duplicate delivery intervals")
    if not np.isfinite(frame["price"].to_numpy()).all():
        raise ValueError("non-finite price")
    if set(frame["resolution"]) != {"PT15M"}:
        raise ValueError("protocol requires observed PT15M, not upsampled hourly values")
    expected = pd.date_range(start, end, freq="15min", inclusive="left")
    if (
        list(frame["date"]) != list(expected)
        or not (frame["end"] == frame["date"] + pd.Timedelta(minutes=15)).all()
    ):
        raise ValueError("delivery coverage has gaps, overlaps or boundary mismatch")
    local = pd.DatetimeIndex(frame["date"]).tz_convert("Europe/Berlin")
    counts = Counter(str(t.date()) for t in local)
    quality = {
        "zone": zone,
        "intervals": len(frame),
        "physical_hours": len(frame) / 4,
        "duplicates": 0,
        "missing_intervals": 0,
        "outside_intervals_trimmed": outside,
        "resolution_counts": dict(Counter(frame["resolution"])),
        "local_day_counts": dict(sorted(counts.items())),
        "negative_intervals": int((frame["price"] < 0).sum()),
        "zero_intervals": int((frame["price"] == 0).sum()),
        "price_min": float(frame["price"].min()),
        "price_max": float(frame["price"].max()),
    }
    native = frame[["date", "price"]].copy()
    # Complete 4-slot UTC hours only. Admission above makes a partial mean impossible.
    hourly = native.set_index("date").resample("h").mean().reset_index()
    quality["hourly_intervals"] = len(hourly)
    quality["mean_absolute_native_minus_hourly"] = float(
        np.abs(native["price"].to_numpy() - np.repeat(hourly["price"].to_numpy(), 4)).mean()
    )
    quality["negative_intervals_hidden_by_hourly"] = int(
        ((native["price"].to_numpy() < 0) & (np.repeat(hourly["price"].to_numpy(), 4) >= 0)).sum()
    )
    return native, hourly, quality


def calendar_table(frame):
    result = frame.copy()
    local = pd.DatetimeIndex(result["date"]).tz_convert("Europe/Berlin")
    hour = local.hour + local.minute / 60
    for label, values, period in (("hour", hour, 24), ("weekday", local.dayofweek, 7)):
        phase = 2 * np.pi * np.asarray(values) / period
        result[label + "_sin"], result[label + "_cos"] = np.sin(phase), np.cos(phase)
    return result


def build_study_config():
    sources, cases, models, comparisons = [], [], [], []
    calendar = ["hour_sin", "hour_cos", "weekday_sin", "weekday_cos"]
    for zone in ZONES:
        for view, steps in (("native", 4), ("hourly", 1)):
            key = zone + "-" + view
            sources.append(
                {
                    "source_id": key,
                    "path": f"tables/{key}.csv",
                    "time_column": "date",
                    "frequency": "15min" if steps == 4 else "h",
                }
            )
            base = {
                "source_id": key,
                "target_columns": ["price"],
                "context_length": 168 * steps,
                "horizon": 24 * steps,
                "quantiles": [],
                "origins": [
                    int((t.tz_convert("UTC") - START) / pd.Timedelta(minutes=60 / steps))
                    for t in ORIGINS
                ],
            }
            for condition in ("T", "H", "F"):
                case = {**base, "case_id": key + "-" + condition}
                if condition == "H":
                    case["past_covariates"] = calendar
                if condition == "F":
                    case["future_covariates"] = calendar
                cases.append(case)
            for name, model_name, kwargs in (
                ("last", "last_value", {}),
                ("daily", "seasonal_naive", {"seasonal_period": 24 * steps}),
                ("weekly", "seasonal_naive", {"seasonal_period": 168 * steps}),
            ):
                model_key = "last" if name == "last" else view + "-" + name
                existing = next((m for m in models if m["model_key"] == model_key), None)
                if existing is not None:
                    existing["cases"].append(key + "-T")
                else:
                    models.append(
                        {
                            "model_key": model_key,
                            "model_name": model_name,
                            "adapter_kwargs": kwargs,
                            "cases": [key + "-T"],
                        }
                    )
            comparisons.append(
                {
                    "name": key + "-future-calendar",
                    "left": {"case_id": key + "-H", "model_key": "chronos2"},
                    "right": {"case_id": key + "-F", "model_key": "chronos2"},
                    "require_same_history": True,
                }
            )
    models.append(
        {
            "model_key": "chronos2",
            "model_name": "chronos2_direct",
            "model_id": "amazon/chronos-2",
            "cases": [c["case_id"] for c in cases if c["case_id"].endswith(("-H", "-F"))],
            "adapter_kwargs": {
                "revision": "29ec3766d36d6f73f0696f85560a422f50e8498c",
                "device_map": "cpu",
            },
        }
    )
    return {
        "schema_version": 1,
        "name": protocol()["name"],
        "sources": sources,
        "cases": cases,
        "models": models,
        "comparisons": comparisons,
        "max_cells": 140,
        "metrics": ["mae", "rmse"],
        "limitations": protocol()["limitations"],
        "step_group_size": 4,
    }


def materialize_prices(output):
    output = Path(output)
    freeze_protocol(output)
    receipt = read_json(output / "downloads.json")
    if receipt["protocol"] != protocol()["name"] or set(receipt["zones"]) != set(ZONES):
        raise ValueError("download receipt differs from the two-zone protocol")
    qualities = []
    for zone in ZONES:
        frames = []
        for record in receipt["zones"][zone]:
            path = output / record["path"]
            if path.parent != output / "raw":
                raise ValueError("raw response path is outside the capture directory")
            data = path.read_bytes()
            if sha256_bytes(data) != record["sha256"]:
                raise ValueError("raw response is missing or changed")
            frames.append(parse_price_xml(data, zone))
        native, hourly, quality = admit_prices(frames, zone)
        qualities.append(quality)
        for view, frame in (("native", native), ("hourly", hourly)):
            path = output / "tables" / f"{zone}-{view}.csv"
            data = calendar_table(frame).to_csv(index=False, lineterminator="\n").encode("utf-8")
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.read_bytes() != data:
                raise ValueError("derived table changed; keep existing study and use a new output")
            if not path.exists():
                atomic_write(path, data)
    write_json(
        output / "quality.json",
        {
            "status": "admitted",
            "zones": qualities,
            "checked_at_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "complete observed intervals; historical publication vintages not verified",
        },
    )
    config = build_study_config()
    write_json(output / "study_config.json", config)
    return config
