"""Create a complete, editable study example using core dependencies only."""

import csv
from datetime import datetime, timedelta
from pathlib import Path

from tsfm_lab.study.artifacts import write_json


def create_demo(output):
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("demo output must be an empty directory.")
    output.mkdir(parents=True, exist_ok=True)
    with (output / "data.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["date", "target"])
        for index in range(48):
            writer.writerow([(datetime(2025, 1, 1) + timedelta(hours=index)).isoformat(), index])
    config = {
        "schema_version": 1,
        "name": "first-study",
        "max_cells": 4,
        "sources": [
            {"source_id": "demo", "path": "data.csv", "time_column": "date", "frequency": "h"}
        ],
        "cases": [
            {
                "case_id": "target-only",
                "source_id": "demo",
                "target_columns": ["target"],
                "context_length": 12,
                "horizon": 4,
                "origins": [20, 36],
                "quantiles": [],
            }
        ],
        "models": [
            {"model_key": "last", "model_name": "last_value"},
            {
                "model_key": "seasonal",
                "model_name": "seasonal_naive",
                "adapter_kwargs": {"seasonal_period": 4},
            },
        ],
        "metrics": ["mae", "rmse"],
        "comparisons": [
            {
                "name": "baseline-comparison",
                "left": {"case_id": "target-only", "model_key": "last"},
                "right": {"case_id": "target-only", "model_key": "seasonal"},
                "require_same_history": True,
            }
        ],
    }
    write_json(output / "config.json", config)
    return output / "config.json", output / "study"
