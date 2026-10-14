from __future__ import annotations

import numpy as np
import pandas as pd

from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.protocol.request import build_forecast_request
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.protocol.runtime import iter_requests
from tsfm_lab.protocol.window import materialize_window
from tsfm_lab.tasks.availability import (
    FeatureAvailabilityKind,
    FeatureAvailabilityRule,
    InformationAvailabilityContract,
)
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _base_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=8, freq="h"),
            "y": np.arange(8, dtype=np.float32),
            "z": np.arange(20, 28, dtype=np.float32),
            "observed": np.arange(100, 108, dtype=np.float32),
            "known": np.arange(200, 208, dtype=np.float32),
            "region": ["north"] * 8,
        }
    )


def _request(
    spec: DatasetSpec,
    *,
    quantiles: tuple[float, ...] = (0.1, 0.5, 0.9),
    availability: InformationAvailabilityContract | None = None,
):
    dataset = ForecastDataset(spec=spec, frame=_base_frame().loc[:, _required_columns(spec)])
    task = ForecastTaskSpec(
        task_id=f"probe:{spec.dataset_id}",
        dataset=spec,
        horizon=2,
        context_length=4,
        quantiles=quantiles,
        availability=availability,
    )
    window = materialize_window(dataset, task, ForecastOrigin(target_start_index=6))
    return window, build_forecast_request(window, task)


def _required_columns(spec: DatasetSpec) -> list[str]:
    columns: list[str] = []
    if spec.time_column is not None:
        columns.append(spec.time_column)
    columns.extend(spec.series_id_columns)
    columns.extend(spec.feature_columns)
    columns.extend(spec.static_features)
    return list(dict.fromkeys(columns))


def test_core8_p1_univariate_point_only() -> None:
    spec = DatasetSpec(
        dataset_id="p1-point-only",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
    )
    _, request = _request(spec, quantiles=())

    assert request.target_columns == ("y",)
    assert request.quantiles == ()
    assert request.horizon == 2


def test_core8_p2_univariate_probabilistic() -> None:
    spec = DatasetSpec(
        dataset_id="p2-quantile",
        target_columns=("y",),
        time_column="timestamp",
        frequency="1h",
    )
    _, request = _request(spec)

    assert request.quantiles == (0.1, 0.5, 0.9)
    assert request.target_columns == ("y",)


def test_core8_p3_multivariate_target() -> None:
    spec = DatasetSpec(
        dataset_id="p3-multitarget",
        target_columns=("y", "z"),
        time_column="timestamp",
        frequency="1h",
    )
    window, request = _request(spec)

    assert request.target_columns == ("y", "z")
    assert tuple(request.history.columns) == ("y", "z")
    assert tuple(window.evaluation_target.columns) == ("y", "z")


def test_core8_p4_panel_multi_series() -> None:
    frame = pd.DataFrame(
        {
            "series": ["a"] * 6 + ["b"] * 6,
            "timestamp": list(range(6)) + list(range(6)),
            "y": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0],
        }
    )
    spec = DatasetSpec(
        dataset_id="p4-panel",
        target_columns=("y",),
        time_column="timestamp",
        series_id_columns=("series",),
    )
    dataset = ForecastDataset(spec=spec, frame=frame)
    task = ForecastTaskSpec(
        task_id="probe:p4-panel",
        dataset=spec,
        horizon=1,
        context_length=2,
        quantiles=(),
    )

    requests = tuple(iter_requests(dataset, task, RollingOriginProtocol.single_holdout()))

    assert [request.series_key for request in requests] == [("a",), ("b",)]
    assert all(request.horizon == 1 for request in requests)


def test_core8_p5_observed_covariate_with_publication_lag() -> None:
    spec = DatasetSpec(
        dataset_id="p5-observed-lag",
        target_columns=("y",),
        past_covariates=("observed",),
        time_column="timestamp",
        frequency="1h",
    )
    availability = InformationAvailabilityContract(
        (
            FeatureAvailabilityRule(
                "y",
                FeatureAvailabilityKind.TARGET,
                max_future_steps=0,
            ),
            FeatureAvailabilityRule(
                "observed",
                FeatureAvailabilityKind.OBSERVED,
                publication_lag_steps=2,
                max_future_steps=0,
            ),
        )
    )
    _, request = _request(spec, availability=availability)

    assert request.past_covariates == ("observed",)
    assert request.history_available["observed"].tolist() == [True, True, False, False]
    assert request.history["observed"].iloc[-2:].isna().all()


def test_core8_p6_known_future_covariate() -> None:
    spec = DatasetSpec(
        dataset_id="p6-known-future",
        target_columns=("y",),
        future_covariates=("known",),
        time_column="timestamp",
        frequency="1h",
    )
    _, request = _request(spec)

    assert request.future_covariates == ("known",)
    assert request.future_known["known"].tolist() == [206.0, 207.0]


def test_core8_p7_static_feature() -> None:
    spec = DatasetSpec(
        dataset_id="p7-static",
        target_columns=("y",),
        static_features=("region",),
        time_column="timestamp",
        frequency="1h",
    )
    _, request = _request(spec)

    assert request.static_feature_names == ("region",)
    assert request.static_features == {"region": "north"}


def test_core8_p8_rich_mixed_request_preserves_roles_and_excludes_truth() -> None:
    spec = DatasetSpec(
        dataset_id="p8-rich",
        target_columns=("y",),
        past_covariates=("observed",),
        future_covariates=("known",),
        static_features=("region",),
        time_column="timestamp",
        frequency="1h",
    )
    availability = InformationAvailabilityContract(
        (
            FeatureAvailabilityRule(
                "y",
                FeatureAvailabilityKind.TARGET,
                max_future_steps=0,
            ),
            FeatureAvailabilityRule(
                "observed",
                FeatureAvailabilityKind.OBSERVED,
                publication_lag_steps=1,
                max_future_steps=0,
            ),
            FeatureAvailabilityRule(
                "known",
                FeatureAvailabilityKind.KNOWN_FUTURE,
                max_future_steps=2,
            ),
            FeatureAvailabilityRule(
                "region",
                FeatureAvailabilityKind.STATIC,
                max_future_steps=None,
            ),
        )
    )
    window, request = _request(spec, availability=availability)

    assert tuple(request.history.columns) == ("y", "observed", "known")
    assert request.past_covariates == ("observed",)
    assert request.future_covariates == ("known",)
    assert request.static_feature_names == ("region",)
    assert request.history_available["observed"].tolist() == [True, True, True, False]
    assert request.future_known["known"].tolist() == [206.0, 207.0]
    assert request.static_features == {"region": "north"}
    assert hasattr(window, "evaluation_target")
    assert not hasattr(request, "evaluation_target")
