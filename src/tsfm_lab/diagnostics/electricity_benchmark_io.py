"""Lossless normalized-table snapshots for A7 model-free replay.

Original SMARD bytes are verified when preparing; replay checks these retained
logical tables against the original A5 content hashes, not a new CSV identity.
"""

from dataclasses import asdict

import pandas as pd

from tsfm_lab._internal.artifact_io import read_json, write_json
from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.tasks.dataset import DatasetSpec


def write_table(path, dataset):
    columns = []
    for name in dataset.frame:
        series = dataset.frame[name]
        if pd.api.types.is_datetime64_any_dtype(series.dtype):
            kind, values = (
                "timestamp_utc",
                [pd.Timestamp(v).tz_convert("UTC").isoformat() for v in series],
            )
        elif pd.api.types.is_float_dtype(series.dtype):
            kind, values = "float", [float(v).hex() for v in series]
        elif pd.api.types.is_integer_dtype(series.dtype):
            kind, values = "int", [int(v) for v in series]
        else:
            kind, values = "str", [str(v) for v in series]
        columns.append({"name": name, "kind": kind, "values": values})
    write_json(path, {"schema_version": 1, "spec": asdict(dataset.spec), "columns": columns})


def read_table(path):
    raw = read_json(path)
    if raw["schema_version"] != 1:
        raise ValueError("unknown A7 table snapshot schema.")
    columns = {}
    for column in raw["columns"]:
        name, kind, values = column["name"], column["kind"], column["values"]
        if name in columns:
            raise ValueError("duplicate snapshot column.")
        if kind == "timestamp_utc":
            values = pd.to_datetime(values, utc=True)
        elif kind == "float":
            values = [float.fromhex(v) for v in values]
        elif kind not in {"int", "str"}:
            raise ValueError("unknown snapshot column kind.")
        columns[name] = values
    return ForecastDataset(DatasetSpec(**raw["spec"]), pd.DataFrame(columns))
