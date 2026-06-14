import numpy as np
import pytest

from tsfm_lab.core.result import ForecastResult


def test_forecast_result_validate_passes():
    result = ForecastResult(
        mean=np.zeros((24, 3), dtype=np.float32),
        quantiles=np.zeros((3, 24, 3), dtype=np.float32),
        quantile_levels=[0.1, 0.5, 0.9],
        model_name="dummy",
        feature_names=["a", "b", "c"],
        metadata={},
    )

    result.validate()


def test_forecast_result_rejects_non_array_mean():
    result = ForecastResult(
        mean=[[0.0, 0.0]],
        quantiles=np.zeros((1, 1, 2), dtype=np.float32),
        quantile_levels=[0.5],
        model_name="dummy",
        feature_names=["a", "b"],
        metadata={},
    )

    with pytest.raises(TypeError, match="mean must be a numpy array"):
        result.validate()


def test_forecast_result_rejects_wrong_mean_rank():
    result = ForecastResult(
        mean=np.zeros((2, 3, 1), dtype=np.float32),
        quantiles=np.zeros((1, 2, 3), dtype=np.float32),
        quantile_levels=[0.5],
        model_name="dummy",
        feature_names=["a", "b", "c"],
        metadata={},
    )

    with pytest.raises(ValueError, match="mean must have shape"):
        result.validate()


def test_forecast_result_rejects_inconsistent_shapes():
    result = ForecastResult(
        mean=np.zeros((24, 2), dtype=np.float32),
        quantiles=np.zeros((3, 24, 3), dtype=np.float32),
        quantile_levels=[0.1, 0.5, 0.9],
        model_name="dummy",
        feature_names=["a", "b", "c"],
        metadata={},
    )

    with pytest.raises(ValueError, match="mean shape is inconsistent"):
        result.validate()


def test_forecast_result_rejects_non_finite_mean():
    result = ForecastResult(
        mean=np.array([[np.nan, 0.0]], dtype=np.float32),
        quantiles=np.zeros((1, 1, 2), dtype=np.float32),
        quantile_levels=[0.5],
        model_name="dummy",
        feature_names=["a", "b"],
        metadata={},
    )

    with pytest.raises(ValueError, match="mean contains NaN or Inf"):
        result.validate()


def test_forecast_result_rejects_non_finite_quantiles():
    result = ForecastResult(
        mean=np.zeros((1, 2), dtype=np.float32),
        quantiles=np.array([[[0.0, np.inf]]], dtype=np.float32),
        quantile_levels=[0.5],
        model_name="dummy",
        feature_names=["a", "b"],
        metadata={},
    )

    with pytest.raises(ValueError, match="quantiles contains NaN or Inf"):
        result.validate()


def test_forecast_result_rejects_quantile_level_count_mismatch():
    result = ForecastResult(
        mean=np.zeros((24, 3), dtype=np.float32),
        quantiles=np.zeros((3, 24, 3), dtype=np.float32),
        quantile_levels=[0.1, 0.5],
        model_name="dummy",
        feature_names=["a", "b", "c"],
        metadata={},
    )

    with pytest.raises(ValueError, match="len\\(quantile_levels\\)"):
        result.validate()


def test_forecast_result_rejects_feature_name_count_mismatch():
    result = ForecastResult(
        mean=np.zeros((24, 3), dtype=np.float32),
        quantiles=np.zeros((3, 24, 3), dtype=np.float32),
        quantile_levels=[0.1, 0.5, 0.9],
        model_name="dummy",
        feature_names=["a", "b"],
        metadata={},
    )

    with pytest.raises(ValueError, match="len\\(feature_names\\)"):
        result.validate()


def test_forecast_result_rejects_unsorted_quantiles():
    result = ForecastResult(
        mean=np.zeros((24, 3), dtype=np.float32),
        quantiles=np.zeros((3, 24, 3), dtype=np.float32),
        quantile_levels=[0.5, 0.1, 0.9],
        model_name="dummy",
        feature_names=["a", "b", "c"],
        metadata={},
    )

    with pytest.raises(ValueError, match="quantile_levels must be sorted"):
        result.validate()


def test_forecast_result_point_property_is_backward_compatible_alias():
    mean = np.zeros((2, 1), dtype=np.float32)
    result = ForecastResult(
        mean=mean,
        quantiles=np.zeros((1, 2, 1), dtype=np.float32),
        quantile_levels=[0.5],
        model_name="dummy",
        feature_names=["target"],
        metadata={"point_forecast_source": "q0.5_median"},
    )

    assert result.point is mean
