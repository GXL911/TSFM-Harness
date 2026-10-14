from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from tsfm_lab.adapters.base import BaseZeroShotForecaster
from tsfm_lab.adapters.capabilities import AdapterCapabilityError
from tsfm_lab.core.result import ForecastResult
from tsfm_lab.execution.adapter import ForecastAdapterSession
from tsfm_lab.protocol.request import ForecastRequest
from tsfm_lab.runtime.job import ModelRoute
from tsfm_lab.tasks.origin import ForecastOrigin


class _LoadCountingLegacyForecaster(BaseZeroShotForecaster):
    model_name = "unregistered-load-counting"

    def __init__(self) -> None:
        self.load_calls = 0
        self.forecast_calls = 0

    def load(self):
        self.load_calls += 1
        return self

    def forecast(
        self,
        X: np.ndarray,
        quantiles: list[float],
        pred_len: int,
    ) -> ForecastResult:
        self.forecast_calls += 1
        raise AssertionError("incompatible request must fail before forecast")


def _rich_request() -> ForecastRequest:
    return ForecastRequest(
        task_fingerprint="a" * 64,
        origin=ForecastOrigin(target_start_index=4),
        series_key=(),
        horizon=2,
        quantiles=(0.1, 0.5, 0.9),
        frequency="h",
        target_columns=("y",),
        past_covariates=("observed",),
        future_covariates=(),
        static_feature_names=(),
        history=pd.DataFrame(
            {
                "y": [1.0, 2.0, 3.0, 4.0],
                "observed": [10.0, 11.0, 12.0, 13.0],
            }
        ),
        history_available=pd.DataFrame(
            {
                "y": [True, True, True, True],
                "observed": [True, True, True, True],
            },
            dtype=bool,
        ),
        future_known=pd.DataFrame(index=range(2)),
        static_features={},
    )


def test_incompatible_request_fails_before_backend_load_or_cache_insertion() -> None:
    forecaster = _LoadCountingLegacyForecaster()
    session = ForecastAdapterSession(
        forecaster_factory=lambda *args, **kwargs: forecaster,
        session_id="capability-preflight",
    )

    with pytest.raises(AdapterCapabilityError, match="past covariates"):
        session.execute(
            _rich_request(),
            ModelRoute.from_dict("unregistered-load-counting"),
        )

    assert forecaster.load_calls == 0
    assert forecaster.forecast_calls == 0
    assert session.cached_route_fingerprints == ()
    session.close()
