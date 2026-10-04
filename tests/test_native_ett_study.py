"""Study compilation uses an explicitly substituted unit fixture, no network."""

import hashlib

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.diagnostics import chronos2_native_ett as study


def test_study_materializes_same_history_and_truth_for_future_information_pair(
    tmp_path, monkeypatch
):
    frame = pd.DataFrame(
        {
            "date": pd.date_range("2016-07-01", periods=240, freq="h"),
            "OT": np.arange(240, dtype=float),
        }
    )
    for index, name in enumerate(study.MEASUREMENTS):
        frame[name] = np.arange(240, dtype=float) + index
    path = tmp_path / "unit-only.csv"
    frame.to_csv(path, index=False)
    monkeypatch.setattr(study, "DATA_SHA256", hashlib.sha256(path.read_bytes()).hexdigest())
    cases, targets, requests = study.compile_study(path, origins=(168, 192))
    assert len(cases) == 4 and len(requests) == 8
    for origin in (168, 192):
        a = requests[("calendar_history_only", origin)]
        b = requests[("calendar_future_known", origin)]
        pd.testing.assert_frame_equal(a.history, b.history)
        assert a.future_known.shape == (24, 0)
        assert tuple(b.future_known.columns) == study.CALENDAR
        assert not set(b.future_known.columns) & set(study.MEASUREMENTS + ("OT",))
        np.testing.assert_array_equal(
            targets[("calendar_history_only", origin)].values,
            targets[("calendar_future_known", origin)].values,
        )


def test_unpinned_dataset_is_rejected_before_compilation(tmp_path):
    path = tmp_path / "wrong.csv"
    path.write_text("date,OT\n2016-01-01,1\n")
    with pytest.raises(ValueError, match="pinned source"):
        study.compile_study(path)
