import numpy as np
import pytest

from tsfm_lab.adapters.baselines import (
    LastValueForecaster,
    MovingAverageForecaster,
    SeasonalNaiveForecaster,
)
from tsfm_lab.core.point import PointKind
from tsfm_lab.core.registry import get_forecaster
from tsfm_lab.core.semantics import CrossFeatureSemantics, InputLayout, UncertaintySource
from tsfm_lab.evaluation.metrics import evaluate_forecast


def test_last_value_repeats_latest_row_and_records_metadata():
    X = np.array(
        [
            [1.0, 10.0],
            [2.0, 20.0],
            [4.0, 40.0],
            [7.0, 70.0],
        ],
        dtype=np.float32,
    )

    result = LastValueForecaster().forecast(X, quantiles=[0.1, 0.5, 0.9], pred_len=3)

    result.validate()
    np.testing.assert_allclose(result.point, [[7.0, 70.0], [7.0, 70.0], [7.0, 70.0]])
    assert result.quantiles.shape == (3, 3, 2)
    assert result.metadata["model_id"] == "baseline/last_value"
    assert result.point_kind is PointKind.LAST_OBSERVATION
    assert result.semantics.input_layout is InputLayout.JOINT_MATRIX
    assert result.semantics.cross_feature_semantics is CrossFeatureSemantics.RULE_INDEPENDENT
    assert result.semantics.uncertainty_source is UncertaintySource.EMPIRICAL_RESIDUAL_QUANTILES
    assert result.metadata["training_mode"] == "non_trained_rule"


def test_last_value_quantiles_use_one_step_residuals_per_feature():
    X = np.array(
        [
            [0.0, 0.0],
            [1.0, 2.0],
            [3.0, 6.0],
            [6.0, 12.0],
        ],
        dtype=np.float32,
    )

    result = LastValueForecaster().forecast(X, quantiles=[0.5], pred_len=1)

    np.testing.assert_allclose(result.quantiles[0], [[8.0, 16.0]])


def test_seasonal_naive_repeats_latest_seasonal_cycle():
    X = np.arange(12, dtype=np.float32).reshape(6, 2)

    result = SeasonalNaiveForecaster(seasonal_period=3).forecast(
        X,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=5,
    )

    np.testing.assert_allclose(result.point, [X[3], X[4], X[5], X[3], X[4]])
    assert result.metadata["model_id"] == "baseline/seasonal_naive_p3"
    assert result.point_kind is PointKind.SEASONAL_LAG_OBSERVATION
    assert result.metadata["training_mode"] == "non_trained_rule"


def test_point_only_seasonal_forecast_needs_one_cycle_but_no_residual_rows():
    history = np.arange(168, dtype=np.float32).reshape(-1, 1)
    adapter = SeasonalNaiveForecaster(seasonal_period=168)
    forecast = adapter.forecast(history, quantiles=[], pred_len=24)
    np.testing.assert_array_equal(forecast.point, history[:24])
    assert forecast.quantiles.shape == (0, 24, 1)
    with pytest.raises(ValueError, match="169 context rows"):
        adapter.forecast(history, quantiles=[0.5], pred_len=24)


def test_moving_average_repeats_latest_window_mean():
    X = np.arange(12, dtype=np.float32).reshape(6, 2)

    result = MovingAverageForecaster(window=3).forecast(
        X,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=2,
    )

    expected = np.repeat(X[-3:].mean(axis=0, keepdims=True), 2, axis=0)
    np.testing.assert_allclose(result.point, expected)
    assert result.metadata["model_id"] == "baseline/moving_average_w3"
    assert result.point_kind is PointKind.ROLLING_WINDOW_MEAN
    assert result.metadata["training_mode"] == "non_trained_rule"


def test_windowed_baselines_reject_short_context():
    X = np.ones((3, 2), dtype=np.float32)

    with pytest.raises(ValueError, match="requires at least 5 context rows"):
        SeasonalNaiveForecaster(seasonal_period=4).forecast(
            X,
            quantiles=[0.1, 0.9],
            pred_len=1,
        )

    with pytest.raises(ValueError, match="requires at least 5 context rows"):
        MovingAverageForecaster(window=4).forecast(
            X,
            quantiles=[0.1, 0.9],
            pred_len=1,
        )


def test_baselines_are_registered():
    assert isinstance(get_forecaster("last_value"), LastValueForecaster)
    assert isinstance(get_forecaster("seasonal_naive"), SeasonalNaiveForecaster)
    assert isinstance(get_forecaster("moving_average"), MovingAverageForecaster)


def test_baseline_fake_holdout_metrics_match_reference_values():
    from tsfm_lab.data.fake import make_fake_X

    X_full = make_fake_X(T=600, F=6, seed=42)
    X_context = X_full[:-48]
    y_true = X_full[-48:]

    cases = [
        ("last_value", LastValueForecaster(), 1.360934, 0.495316),
        ("seasonal_naive", SeasonalNaiveForecaster(), 0.597398, 0.188470),
        ("moving_average", MovingAverageForecaster(), 0.894497, 0.263451),
    ]

    for model_name, forecaster, expected_mae, expected_pinball in cases:
        result = forecaster.forecast(X_context, quantiles=[0.1, 0.5, 0.9], pred_len=48)
        scores = evaluate_forecast(y_true, result)

        assert result.model_name == model_name
        assert scores["mae"] == pytest.approx(expected_mae, abs=5e-7)
        assert scores["mean_pinball_loss"] == pytest.approx(expected_pinball, abs=5e-7)


def test_residual_quantile_helper_rejects_empty_residuals():
    from tsfm_lab.adapters.baselines import _residual_quantile_array

    with pytest.raises(ValueError, match="at least one historical error row"):
        _residual_quantile_array(
            point=np.ones((2, 3), dtype=np.float32),
            residuals=np.empty((0, 3), dtype=np.float32),
            quantiles=[0.1, 0.9],
        )


def test_last_value_allows_horizon_longer_than_context():
    X = np.arange(20, dtype=np.float32).reshape(10, 2)
    result = LastValueForecaster().forecast(
        X,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=12,
    )

    assert result.point.shape == (12, 2)
    assert result.quantiles.shape == (3, 12, 2)
