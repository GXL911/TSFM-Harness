import numpy as np
import pytest

from tsfm_lab.adapters.moirai2_uni2ts import (
    Moirai2Uni2TSForecaster,
    _forecast_objects_to_result,
)
from tsfm_lab.core.point import PointKind


class DummyQuantileForecast:
    def __init__(self, mean, quantiles):
        self.mean = np.asarray(mean, dtype=np.float32)
        self._quantiles = {
            float(q): np.asarray(values, dtype=np.float32) for q, values in quantiles.items()
        }

    def quantile(self, q):
        return self._quantiles[float(q)]


class DummySampleForecast:
    def __init__(self, samples):
        self.samples = np.asarray(samples, dtype=np.float32)


def test_moirai2_converter_uses_median_as_point_and_quantiles():
    forecasts = [
        DummyQuantileForecast(
            mean=[1, 2, 3, 4],
            quantiles={
                0.1: [0, 1, 2, 3],
                0.5: [1, 2, 3, 4],
                0.9: [2, 3, 4, 5],
            },
        ),
        DummyQuantileForecast(
            mean=[10, 20, 30, 40],
            quantiles={
                0.1: [9, 19, 29, 39],
                0.5: [10, 20, 30, 40],
                0.9: [11, 21, 31, 41],
            },
        ),
    ]

    result = _forecast_objects_to_result(
        forecasts=forecasts,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=4,
        feature_names=["a", "b"],
        model_name="moirai2",
        model_id="dummy",
        context_length=100,
        freq="h",
    )

    assert result.point.shape == (4, 2)
    assert result.quantiles.shape == (3, 4, 2)
    assert result.quantile_levels == [0.1, 0.5, 0.9]
    assert result.point_kind is PointKind.Q0_5_MEDIAN
    assert result.metadata["backend"] == "uni2ts_gluonts"
    assert result.metadata["forecast_object_types"] == ["DummyQuantileForecast"]

    np.testing.assert_allclose(result.point[:, 0], [1, 2, 3, 4])
    np.testing.assert_allclose(result.quantiles[0, :, 1], [9, 19, 29, 39])
    np.testing.assert_allclose(result.quantiles[2, :, 0], [2, 3, 4, 5])


def test_moirai2_converter_falls_back_to_samples():
    samples = np.asarray(
        [
            [0, 1, 2, 3],
            [1, 2, 3, 4],
            [2, 3, 4, 5],
        ],
        dtype=np.float32,
    )

    result = _forecast_objects_to_result(
        forecasts=[DummySampleForecast(samples)],
        quantiles=[0.5],
        pred_len=4,
        feature_names=["a"],
        model_name="moirai2",
        model_id="dummy",
        context_length=100,
        freq="h",
    )

    assert result.point.shape == (4, 1)
    assert result.quantiles.shape == (1, 4, 1)
    np.testing.assert_allclose(result.point[:, 0], [1, 2, 3, 4])
    np.testing.assert_allclose(result.quantiles[0, :, 0], [1, 2, 3, 4])


def test_moirai2_converter_rejects_forecast_count_mismatch():
    with pytest.raises(ValueError, match="Expected one forecast per feature"):
        _forecast_objects_to_result(
            forecasts=[],
            quantiles=[0.5],
            pred_len=4,
            feature_names=["a"],
            model_name="moirai2",
            model_id="dummy",
            context_length=100,
            freq="h",
        )


def test_moirai2_converter_rejects_short_quantile_forecast():
    forecast = DummyQuantileForecast(
        mean=[1, 2, 3, 4],
        quantiles={0.5: [1, 2]},
    )

    with pytest.raises(ValueError, match="expected at least pred_len=4"):
        _forecast_objects_to_result(
            forecasts=[forecast],
            quantiles=[0.5],
            pred_len=4,
            feature_names=["a"],
            model_name="moirai2",
            model_id="dummy",
            context_length=100,
            freq="h",
        )


def test_moirai2_converter_rejects_malformed_samples():
    with pytest.raises(ValueError, match="must have shape \\[S, H\\]"):
        _forecast_objects_to_result(
            forecasts=[DummySampleForecast(np.ones((2, 3, 4), dtype=np.float32))],
            quantiles=[0.5],
            pred_len=3,
            feature_names=["a"],
            model_name="moirai2",
            model_id="dummy",
            context_length=100,
            freq="h",
        )


def test_moirai2_forecast_requires_explicit_frequency():
    forecaster = Moirai2Uni2TSForecaster(freq=None)

    with pytest.raises(ValueError, match="explicit regular sampling frequency"):
        forecaster.forecast(
            X=np.ones((16, 2), dtype=np.float32),
            quantiles=[0.1, 0.5, 0.9],
            pred_len=4,
        )
