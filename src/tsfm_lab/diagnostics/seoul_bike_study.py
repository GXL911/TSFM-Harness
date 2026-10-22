"""Pinned Seoul Bike admission and predeclared descriptive study preparation.

Uses the canonical CSV converter/compiler. No forecasts or outcome-dependent
selection occur here; both pilot and formal plans are fixed before inference.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd

from tsfm_lab._internal.artifact_io import write_json
from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab.study.frozen import prepare_study
from tsfm_lab.study.source import load_source

CSV_SHA256 = "373339b71a8935d69e9af0abf26a70744632119862eeb3919efb389a7b749c60"
CHECKPOINT_REVISION = "29ec3766d36d6f73f0696f85560a422f50e8498c"
CYCLIC = ["hour_sin", "hour_cos", "weekday_sin", "weekday_cos"]
ONE_HOT = [f"hour_{i}" for i in range(24)] + [f"weekday_{i}" for i in range(7)]
SOURCE = {
    "source_id": "uci-seoul-bike",
    "path": "data/SeoulBikeData.csv",
    "sha256": CSV_SHA256,
    "url": "https://archive.ics.uci.edu/static/public/560/seoul+bike+sharing+demand.zip",
    "time_column": "date",
    "frequency": "h",
    "calendar": ["hour", "weekday", "hour_one_hot", "weekday_one_hot"],
    "conversion": {
        "encoding": "cp1252",
        "timestamp_format": "%d/%m/%Y",
        "hour_column": "Hour",
        "timezone": "Asia/Seoul",
        "rename_columns": {"Date": "date", "Rented Bike Count": "target"},
    },
}


def inspect_source(csv_path):
    csv_path = Path(csv_path)
    if sha256_bytes(csv_path.read_bytes()) != CSV_SHA256:
        raise ValueError("Seoul CSV differs from the pinned original bytes.")
    source = {**SOURCE, "path": csv_path.name}
    frame, digest, _ = load_source(source, csv_path.parent)
    times = pd.DatetimeIndex(frame["date"])
    issues = []
    if len(frame) != 8760 or not times.equals(
        pd.date_range("2017-12-01", periods=8760, freq="h", tz="Asia/Seoul")
    ):
        issues.append("source does not cover the pinned unique continuous hourly population")
    if frame.isna().any().any() or (frame["target"] < 0).any():
        issues.append("missing or negative source values")
    if set(frame["Functioning Day"]) != {"Yes", "No"}:
        issues.append("unexpected functioning-day labels")
    if issues:
        raise ValueError("; ".join(issues))
    return frame, {
        "schema_version": 1,
        "csv_sha256": digest,
        "rows": len(frame),
        "grain": "one timestamp/hour",
        "start": times[0].isoformat(),
        "end": times[-1].isoformat(),
        "null_cells": int(frame.isna().sum().sum()),
        "duplicate_timestamps": int(times.duplicated().sum()),
        "zero_targets": int((frame["target"] == 0).sum()),
        "functioning_day_counts": frame["Functioning Day"].value_counts().to_dict(),
        "timezone_interpretation": "Asia/Seoul is an explicit research interpretation; original CSV has no timezone field",
        "admission": "target history and deterministic calendar only; retain all zero/non-functioning hours",
        "excluded_future_inputs": ["weather observations", "Functioning Day", "Holiday"],
        "official_source": "https://archive.ics.uci.edu/dataset/560/seoul+bike+sharing+demand",
        "license": "CC-BY-4.0; UCI DOI 10.24432/C5F62R",
    }


def study_config(frame, *, formal):
    times = pd.DatetimeIndex(frame["date"])
    dates = [
        f"2018-{month:02d}-{day:02d}"
        for month in (1, 4, 7, 10)
        for day in (range(15, 22) if formal else (15, 16))
    ]
    origins = [int(times.get_loc(pd.Timestamp(day, tz="Asia/Seoul"))) for day in dates]
    base = {
        "source_id": SOURCE["source_id"],
        "target_columns": ["target"],
        "context_length": 168,
        "horizon": 24,
        "quantiles": [],
        "origins": origins,
    }
    cases = [
        {**base, "case_id": "T"},
        {**base, "case_id": "H", "past_covariates": CYCLIC},
        {**base, "case_id": "F", "future_covariates": CYCLIC},
        {**base, "case_id": "O", "future_covariates": ONE_HOT},
    ]
    return {
        "schema_version": 1,
        "name": "seoul-bike-formal-v1" if formal else "seoul-bike-pilot-v1",
        "sources": [SOURCE],
        "cases": cases,
        "models": [
            {"model_key": "last", "model_name": "last_value", "cases": ["T"]},
            {
                "model_key": "daily",
                "model_name": "seasonal_naive",
                "adapter_kwargs": {"seasonal_period": 24},
                "cases": ["T"],
            },
            {
                "model_key": "weekly",
                "model_name": "seasonal_naive",
                "adapter_kwargs": {"seasonal_period": 168},
                "cases": ["T"],
            },
            {
                "model_key": "chronos2",
                "model_name": "chronos2_direct",
                "model_id": "amazon/chronos-2",
                "adapter_kwargs": {"revision": CHECKPOINT_REVISION, "device_map": "cpu"},
            },
        ],
        "metrics": ["mae", "rmse"],
        "max_cells": 7 * len(origins),
        "step_group_size": 6,
        "comparisons": [
            {
                "name": "future-given-same-history",
                "left": {"case_id": "H", "model_key": "chronos2"},
                "right": {"case_id": "F", "model_key": "chronos2"},
                "require_same_history": True,
            },
            {
                "name": "calendar-representation",
                "left": {"case_id": "F", "model_key": "chronos2"},
                "right": {"case_id": "O", "model_key": "chronos2"},
            },
            {
                "name": "history-calendar",
                "left": {"case_id": "T", "model_key": "chronos2"},
                "right": {"case_id": "H", "model_key": "chronos2"},
            },
        ],
        "hypotheses": [
            "Predeclared descriptive comparison: quantify H-to-F change without requiring an accuracy gain."
        ],
        "limitations": [
            "Pilot and formal dates were fixed together before inference; pilot's eight dates are included in formal's 28, never count them as independent extra samples.",
            "No performance gate, tuning or outcome-dependent selection; proceed to formal after checking execution correctness even if pilot changes are negative.",
            "Pretraining overlap unknown; no significance or broad generalization claim from four seasonal blocks.",
            "H/F share exact visible history; F/O changes representation as well as history and is not a pure future-information effect.",
            "Timezone is an explicit interpretation; future weather/operating-state observations are not admitted.",
        ],
    }


def prepare_seoul_studies(csv_path, output):
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("Seoul study output must be an empty directory.")
    frame, profile = inspect_source(csv_path)
    (output / "data").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(csv_path, output / SOURCE["path"])
    write_json(output / "admission.json", profile)
    identities = {}
    for label, formal in (("pilot", False), ("formal", True)):
        config = study_config(frame, formal=formal)
        write_json(output / f"{label}.json", config)
        frozen = prepare_study(config, output / label, data_root=output)
        identities[label] = {
            "frozen_fingerprint": frozen["fingerprint"],
            "expected_cells": frozen["compiled"]["expected_cells"],
        }
    write_json(
        output / "preregistration.json",
        {
            "schema_version": 1,
            "studies": identities,
            "selection": "both populations fixed before inference; no pilot-performance gate",
            "profile": profile,
        },
    )
    return identities
