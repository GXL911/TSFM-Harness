import builtins

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.adapters.chronos2_autogluon import Chronos2AutoGluonForecaster
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.semantics import CrossFeatureSemantics, InputLayout, UncertaintySource


def test_chronos2_lazy_import_error_message(monkeypatch):
    original_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "autogluon.timeseries":
            raise ImportError("missing autogluon for test")
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(ImportError, match=r"pip install -e '.\[chronos2\]'"):
        Chronos2AutoGluonForecaster._import_autogluon_predictor()


def test_from_autogluon_forecast_converts_to_forecast_result():
    timestamps = pd.date_range("2000-01-01", periods=2, freq="h")
    forecast_df = pd.DataFrame(
        {
            "item_id": ["feature_0", "feature_0", "feature_1", "feature_1"],
            "timestamp": [*timestamps, *timestamps],
            "mean": [1.0, 2.0, 10.0, 20.0],
            "0.1": [0.5, 1.5, 9.5, 19.5],
            "0.9": [1.5, 2.5, 10.5, 20.5],
        }
    ).set_index(["item_id", "timestamp"])

    result = Chronos2AutoGluonForecaster()._from_autogluon_forecast(
        forecast_df=forecast_df,
        feature_names=["feature_0", "feature_1"],
        quantiles=[0.1, 0.9],
        pred_len=2,
    )

    result.validate()

    assert result.point.shape == (2, 2)
    assert result.quantiles.shape == (2, 2, 2)
    np.testing.assert_allclose(result.point, [[1.0, 10.0], [2.0, 20.0]])
    np.testing.assert_allclose(result.quantiles[0], [[0.5, 9.5], [1.5, 19.5]])
    np.testing.assert_allclose(result.quantiles[1], [[1.5, 10.5], [2.5, 20.5]])
    assert result.semantics.input_layout is InputLayout.FEATURE_AS_ITEM
    assert result.semantics.cross_feature_semantics is CrossFeatureSemantics.SHARED_MODEL_INDEPENDENT
    assert result.semantics.uncertainty_source is UncertaintySource.NATIVE_QUANTILES
    assert result.semantics.uses_future_covariates is False
    assert result.metadata["model_id"] == "autogluon/chronos-2"
    assert result.point_kind is PointKind.BACKEND_MEAN
    assert result.metadata["pred_len"] == 2
    assert result.metadata["requested_quantiles"] == [0.1, 0.9]


def test_resolve_column_accepts_float_or_string_quantile_columns():
    df = pd.DataFrame({"0.1": [1.0], 0.5: [2.0], "mean": [3.0]})

    assert Chronos2AutoGluonForecaster._resolve_column(df, 0.1) == "0.1"
    assert Chronos2AutoGluonForecaster._resolve_column(df, 0.5) == 0.5
    assert Chronos2AutoGluonForecaster._resolve_column(df, "mean") == "mean"


def test_from_autogluon_forecast_rejects_short_forecast():
    timestamps = pd.date_range("2000-01-01", periods=1, freq="h")
    forecast_df = pd.DataFrame(
        {
            "item_id": ["feature_0"],
            "timestamp": timestamps,
            "mean": [1.0],
            "0.1": [0.5],
        }
    ).set_index(["item_id", "timestamp"])

    with pytest.raises(ValueError, match="expected at least pred_len=2"):
        Chronos2AutoGluonForecaster()._from_autogluon_forecast(
            forecast_df=forecast_df,
            feature_names=["feature_0"],
            quantiles=[0.1],
            pred_len=2,
        )


def test_chronos2_forecast_requires_explicit_frequency():
    forecaster = Chronos2AutoGluonForecaster(freq=None)

    with pytest.raises(ValueError, match="explicit regular sampling frequency"):
        forecaster.forecast(
            X=np.ones((16, 2), dtype=np.float32),
            quantiles=[0.1, 0.5, 0.9],
            pred_len=4,
        )


def test_autogluon_fit_receives_selected_checkpoint_identity(tmp_path):
    captured = {}

    class Predictor:
        def __init__(self, **kwargs):
            pass

        def fit(self, data, **kwargs):
            captured.update(kwargs)
            return self

        def predict(self, data):
            return "prediction"

    forecaster = Chronos2AutoGluonForecaster(model_id="custom/chronos2", freq="h")
    assert forecaster._fit_predict(Predictor, "context", 2, [.5], tmp_path, "h") == "prediction"
    assert captured["hyperparameters"] == {
        "Chronos2": {"model_path": "custom/chronos2", "fine_tune": False},
    }
