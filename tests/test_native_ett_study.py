"""Study compilation uses an explicitly substituted unit fixture, no network."""

import hashlib

import numpy as np
import pandas as pd
import pytest

import json
from pathlib import Path

from tsfm_lab.study.config import compile_config
from tsfm_lab.runtime.codec import forecast_request_fingerprint

MEASUREMENTS = ("HUFL", "HULL", "MUFL", "MULL", "LUFL", "LULL")
CALENDAR = ("hour_sin", "hour_cos", "weekday_sin", "weekday_cos")


def config_for(path):
    config = json.loads(
        (Path(__file__).parents[1] / "examples/studies/ett_information_v1.json").read_text()
    )
    config["sources"] = config["sources"][:1]
    config["sources"][0].update(
        path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()
    )
    config["cases"] = config["cases"][:4]
    for case in config["cases"]:
        case["origins"] = [168, 192]
    config["models"] = config["models"][:1]
    config["comparisons"] = config["comparisons"][:2]
    return config


def test_study_materializes_same_history_and_truth_for_future_information_pair(tmp_path):
    frame = pd.DataFrame(
        {
            "date": pd.date_range("2016-07-01", periods=240, freq="h"),
            "OT": np.arange(240, dtype=float),
        }
    )
    for index, name in enumerate(MEASUREMENTS):
        frame[name] = np.arange(240, dtype=float) + index
    path = tmp_path / "unit-only.csv"
    frame.to_csv(path, index=False)
    compiled = compile_config(config_for(path), tmp_path)
    assert len(compiled.cases) == 4 and sum(map(len, compiled.requests.values())) == 8
    requests = {
        (key, r.origin.target_start_index): r
        for key, values in compiled.requests.items()
        for r in values
    }
    for origin in (168, 192):
        a = requests[("ETTh1.cyclic_history", origin)]
        b = requests[("ETTh1.cyclic_future", origin)]
        pd.testing.assert_frame_equal(a.history, b.history)
        assert a.future_known.shape == (24, 0)
        assert tuple(b.future_known.columns) == CALENDAR
        assert not set(b.future_known.columns) & set(MEASUREMENTS + ("OT",))
        np.testing.assert_array_equal(
            compiled.targets[forecast_request_fingerprint(a)].values,
            compiled.targets[forecast_request_fingerprint(b)].values,
        )


def test_unpinned_dataset_is_rejected_before_compilation(tmp_path):
    path = tmp_path / "wrong.csv"
    path.write_text("date,OT\n2016-01-01,1\n")
    config = config_for(path)
    config["sources"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="digest mismatch"):
        compile_config(config, tmp_path)
