"""Owned CSV decoding and explicit deterministic conversion recipes."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pandas as pd

from tsfm_lab._internal.canonical import sha256_bytes
from tsfm_lab.study.calendar import cyclic_calendar_v1
from tsfm_lab.study.schema import _fields
from tsfm_lab.study.schema import SOURCE_FIELDS, validate_conversion


def load_source(source, root):
    _fields(
        source,
        SOURCE_FIELDS,
        ("source_id", "path", "time_column", "frequency"),
        "source",
    )
    conversion = validate_conversion(source)
    path = Path(root) / source["path"]
    data = path.read_bytes()
    digest = sha256_bytes(data)
    if source.get("sha256") is not None and source["sha256"] != digest:
        raise ValueError(f"source digest mismatch: {source['source_id']}.")
    encoding = conversion.get("encoding", "utf-8-sig")
    renames = conversion.get("rename_columns", {})
    # pandas otherwise silently rewrites duplicate CSV header names.
    header = next(csv.reader(data.decode(encoding).splitlines()))
    if len(header) != len(set(header)):
        raise ValueError("CSV column names must be unique.")
    if set(renames) - set(header) or len({renames.get(k, k) for k in header}) != len(header):
        raise ValueError("column conversion references missing names or creates duplicates.")
    reverse = {value: key for key, value in renames.items()}
    frame = pd.read_csv(
        path,
        encoding=encoding,
        dtype={reverse.get(name, name): "string" for name in source.get("series_id_columns", [])},
    )
    frame = frame.rename(columns=renames)
    for column in source.get("series_id_columns", []):
        if frame[column].isna().any():
            raise ValueError("series identity columns cannot contain missing values.")
    time_column = source["time_column"]
    frame[time_column] = pd.to_datetime(
        frame[time_column], format=conversion.get("timestamp_format"), errors="raise"
    )
    if "hour_column" in conversion:
        hours = pd.to_numeric(frame[conversion["hour_column"]], errors="raise")
        if (
            hours.isna().any()
            or not ((hours >= 0) & (hours < 24) & (hours == np.floor(hours))).all()
        ):
            raise ValueError("hour_column must contain integer hours from 0 through 23.")
        if not frame[time_column].eq(frame[time_column].dt.normalize()).all():
            raise ValueError("hour_column conversion requires date-only timestamps.")
        frame[time_column] += pd.to_timedelta(hours, unit="h")
    if "timezone" in conversion:
        if frame[time_column].dt.tz is not None:
            raise ValueError("timezone conversion requires naive source timestamps.")
        frame[time_column] = frame[time_column].dt.tz_localize(
            conversion["timezone"], ambiguous="raise", nonexistent="raise"
        )
    components = source.get("calendar", [])
    for component in components:
        categorical = component.endswith("_one_hot")
        base_component = component.removesuffix("_one_hot")
        if base_component == "hour":
            value, period = frame[time_column].dt.hour, 24
        elif base_component == "weekday":
            value, period = frame[time_column].dt.dayofweek, 7
        else:
            raise ValueError(f"unsupported calendar component: {component}.")
        cyclic = None if categorical else cyclic_calendar_v1(base_component, value.to_numpy())
        derived = (
            [
                (f"{base_component}_{index}", (value == index).astype(float))
                for index in range(period)
            ]
            if categorical
            else [
                (f"{base_component}_{suffix}", cyclic[:, index])
                for index, suffix in enumerate(("sin", "cos"))
            ]
        )
        for name, values in derived:
            if name in frame:
                raise ValueError(f"calendar derivation would overwrite {name}.")
            frame[name] = values
    return frame, digest, path
