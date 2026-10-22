"""Predeclared non-energy populations and information conditions, before outcomes."""

import pandas as pd
import pytest

from tsfm_lab.diagnostics.seoul_bike_study import inspect_source, study_config
from tsfm_lab.study.schema import validate_config


def test_pilot_and_formal_are_predeclared_with_explicit_overlap():
    frame = pd.DataFrame(
        {"date": pd.date_range("2017-12-01", periods=8760, freq="h", tz="Asia/Seoul")}
    )
    pilot, formal = (study_config(frame, formal=value) for value in (False, True))
    for config, n in ((pilot, 8), (formal, 28)):
        validate_config(config)
        assert config["max_cells"] == 7 * n
        assert all(
            len(case["origins"]) == n and case["context_length"] == 168 for case in config["cases"]
        )
        assert all(case["horizon"] == 24 and case["quantiles"] == [] for case in config["cases"])
    assert set(pilot["cases"][0]["origins"]) < set(formal["cases"][0]["origins"])
    actual = frame.iloc[formal["cases"][0]["origins"]]["date"]
    assert set(actual.dt.month) == {1, 4, 7, 10}
    assert set(actual.dt.day) == set(range(15, 22))


def test_future_information_is_deterministic_and_main_comparison_requires_same_history():
    frame = pd.DataFrame(
        {"date": pd.date_range("2017-12-01", periods=8760, freq="h", tz="Asia/Seoul")}
    )
    config = study_config(frame, formal=True)
    _, history, future, one_hot = config["cases"]
    assert history["past_covariates"] == future["future_covariates"]
    assert len(one_hot["future_covariates"]) == 31
    assert config["comparisons"][0]["require_same_history"]
    assert all(model.get("cases") == ["T"] for model in config["models"][:3])
    assert "weather" not in str(config["cases"]).lower()
    assert "Functioning Day" not in str(config["cases"])


def test_source_byte_drift_is_rejected_before_admission(tmp_path):
    path = tmp_path / "SeoulBikeData.csv"
    path.write_text("Date,Rented Bike Count\n2018-01-01,12\n")
    with pytest.raises(ValueError, match="pinned original bytes"):
        inspect_source(path)
