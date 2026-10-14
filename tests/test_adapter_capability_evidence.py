from __future__ import annotations

import numpy as np

from tsfm_lab.adapters.baselines import (
    LastValueForecaster,
    MovingAverageForecaster,
    SeasonalNaiveForecaster,
)
from tsfm_lab.adapters.moirai2_uni2ts import _forecast_objects_to_result
from tsfm_lab.adapters.timesfm_transformers import (
    DEFAULT_TIMESFM_QUANTILES,
    _convert_timesfm_outputs_to_result,
)


class _MedianForecast:
    def __init__(self, values: list[float]) -> None:
        self.mean = np.asarray(values, dtype=np.float32)
        self._median = np.asarray(values, dtype=np.float32)

    def quantile(self, q: float):
        if float(q) != 0.5:
            raise KeyError(q)
        return self._median


def test_all_classical_baselines_materialize_point_only_results() -> None:
    X = np.arange(16, dtype=np.float32).reshape(8, 2)
    routes = (
        LastValueForecaster(),
        SeasonalNaiveForecaster(seasonal_period=3),
        MovingAverageForecaster(window=3),
    )

    for forecaster in routes:
        result = forecaster.forecast(X=X, quantiles=[], pred_len=2)
        assert result.point.shape == (2, 2)
        assert result.quantiles.shape == (0, 2, 2)
        assert result.quantile_levels == []


def test_timesfm_converter_materializes_point_only_result_from_backend_mean() -> None:
    feature_count = 2
    returned_length = 4
    mean_predictions = np.ones((feature_count, returned_length), dtype=np.float32)
    full_predictions = np.zeros(
        (feature_count, returned_length, len(DEFAULT_TIMESFM_QUANTILES) + 1),
        dtype=np.float32,
    )

    result = _convert_timesfm_outputs_to_result(
        mean_predictions=mean_predictions,
        full_predictions=full_predictions,
        requested_quantiles=[],
        source_quantiles=DEFAULT_TIMESFM_QUANTILES,
        pred_len=2,
        feature_names=["a", "b"],
        model_name="timesfm",
        model_id="dummy",
    )

    assert result.point.shape == (2, 2)
    assert result.quantiles.shape == (0, 2, 2)
    assert result.quantile_levels == []


def test_moirai_converter_materializes_point_only_result_from_median() -> None:
    result = _forecast_objects_to_result(
        forecasts=[_MedianForecast([1.0, 2.0, 3.0])],
        quantiles=[],
        pred_len=3,
        feature_names=["a"],
        model_name="moirai2",
        model_id="dummy",
        context_length=16,
        freq="h",
    )

    assert result.point.shape == (3, 1)
    assert result.quantiles.shape == (0, 3, 1)
    assert result.quantile_levels == []
