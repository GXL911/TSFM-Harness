import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd


def load_diagnostic_module():
    script_path = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "backend_diagnostics"
        / "check_chronos2_direct.py"
    )
    spec = importlib.util.spec_from_file_location("check_chronos2_direct", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_make_X_shape():
    module = load_diagnostic_module()

    X = module.make_X()

    assert X.shape == (module.T, module.F)
    assert X.dtype == np.float32


def test_context_and_future_df_shapes():
    module = load_diagnostic_module()

    X = module.make_X()
    context_df = module.make_context_df(X)
    future_df = module.make_future_df(context_df)

    assert len(context_df) == module.T
    assert len(future_df) == module.H
    assert {"id", "timestamp", "y0", "y1", "y2", "known_cov", "past_cov"} <= set(
        context_df.columns
    )
    assert {"id", "timestamp", "known_cov"} <= set(future_df.columns)


def test_summarize_pred_df():
    module = load_diagnostic_module()

    timestamps = pd.date_range("2025-01-05", periods=module.H, freq="h")
    pred_df = pd.DataFrame(
        {
            "id": ["series_0"] * module.H,
            "timestamp": timestamps,
            "target_name": ["y0"] * module.H,
            "predictions": np.arange(module.H),
            "0.1": np.arange(module.H),
            "0.5": np.arange(module.H),
            "0.9": np.arange(module.H),
        }
    )

    summary = module.summarize_pred_df(pred_df)

    assert summary["has_predictions"]
    assert summary["has_target_name"]
    assert summary["has_quantile_columns"]
    assert summary["target_name_counts"] == {"y0": module.H}
    assert summary["columns"] == [
        "id",
        "timestamp",
        "target_name",
        "predictions",
        "0.1",
        "0.5",
        "0.9",
    ]
    assert module.QUANTILES == [0.1, 0.5, 0.9]
