import numpy as np
import pandas as pd

from tsfm_lab import forecast_request, forecast_values, make_fake_X
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.tasks.origin import ForecastOrigin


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


def test_forecast_request_runs_canonical_request_without_durable_runtime():
    history = pd.DataFrame({"price": [10.0, 11.0, 12.0, 13.0]})
    request = ForecastRequest(
        task_fingerprint="task-research-path",
        origin=ForecastOrigin(
            target_start_index=4,
            timestamp="2026-01-01T04:00:00+00:00",
            origin_id="origin-4",
        ),
        series_key=("DE-LU",),
        horizon=2,
        quantiles=(),
        frequency="1h",
        target_columns=("price",),
        past_covariates=(),
        future_covariates=(),
        static_feature_names=(),
        history=history,
        history_available=pd.DataFrame({"price": [True, True, True, True]}),
        future_known=pd.DataFrame(index=range(2)),
        static_features={},
    )

    result = forecast_request(request, model_name="last_value")

    assert result.point.shape == (2, 1)
    assert result.quantiles.shape == (0, 2, 1)
    assert result.feature_names == ["price"]
    np.testing.assert_allclose(result.point[:, 0], [13.0, 13.0])
