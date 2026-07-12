import numpy as np

from tsfm_lab import forecast_values, make_fake_X


def test_forecast_values_returns_arrays_for_explicit_model():
    X = make_fake_X(T=128, F=3, seed=7)

    point, quantiles = forecast_values(
        X=X,
        quantiles=[0.1, 0.5, 0.9],
        pred_len=12,
        model_name="last_value",
    )

    assert isinstance(point, np.ndarray)
    assert isinstance(quantiles, np.ndarray)
    assert point.shape == (12, 3)
    assert quantiles.shape == (3, 12, 3)
