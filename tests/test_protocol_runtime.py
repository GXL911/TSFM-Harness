import numpy as np
import pandas as pd
import pytest

from tsfm_lab.data.dataset import ForecastDataset
from tsfm_lab.data.fake import make_fake_X
from tsfm_lab.evaluation.split import split_single_holdout
from tsfm_lab.protocol.request import build_forecast_request
from tsfm_lab.protocol.rolling import RollingOriginProtocol
from tsfm_lab.protocol.runtime import iter_requests, iter_windows
from tsfm_lab.protocol.window import materialize_window
from tsfm_lab.tasks.availability import (
    FeatureAvailabilityKind,
    FeatureAvailabilityRule,
    InformationAvailabilityContract,
)
from tsfm_lab.tasks.dataset import DatasetSpec
from tsfm_lab.tasks.origin import ForecastOrigin
from tsfm_lab.tasks.spec import ForecastTaskSpec


def _rich_dataset_and_task() -> tuple[ForecastDataset, ForecastTaskSpec]:
    frame = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-01-01", periods=10, freq="h"),
            "y": np.arange(10, dtype=np.float32),
            "load": np.arange(100, 110, dtype=np.float32),
            "calendar": np.arange(200, 210, dtype=np.float32),
            "zone": ["DE"] * 10,
        }
    )
    spec = DatasetSpec(
        dataset_id="toy-rich",
        target_columns=("y",),
        past_covariates=("load",),
        future_covariates=("calendar",),
        static_features=("zone",),
        frequency="1h",
        time_column="timestamp",
        data_revision="toy-v1",
    )
    availability = InformationAvailabilityContract(
        (
            FeatureAvailabilityRule(
                feature="y",
                kind=FeatureAvailabilityKind.TARGET,
                max_future_steps=0,
            ),
            FeatureAvailabilityRule(
                feature="load",
                kind=FeatureAvailabilityKind.OBSERVED,
                publication_lag_steps=2,
                max_future_steps=0,
            ),
            FeatureAvailabilityRule(
                feature="calendar",
                kind=FeatureAvailabilityKind.KNOWN_FUTURE,
                max_future_steps=3,
            ),
            FeatureAvailabilityRule(
                feature="zone",
                kind=FeatureAvailabilityKind.STATIC,
                max_future_steps=None,
            ),
        )
    )
    task = ForecastTaskSpec(
        task_id="toy-rich-task",
        dataset=spec,
        horizon=2,
        context_length=4,
        availability=availability,
    )
    return ForecastDataset(spec=spec, frame=frame), task


def test_forecast_dataset_validates_time_order_and_static_fields():
    dataset, _ = _rich_dataset_and_task()
    assert dataset.series_keys() == ((),)
    assert dataset.series_length() == 10
    assert dataset.static_values() == {"zone": "DE"}

    bad = dataset.frame.copy()
    bad.loc[4, "zone"] = "FR"
    with pytest.raises(ValueError, match="static feature"):
        ForecastDataset(spec=dataset.spec, frame=bad)

    reversed_rows = dataset.frame.iloc[::-1].reset_index(drop=True)
    with pytest.raises(ValueError, match="chronologically ordered"):
        ForecastDataset(spec=dataset.spec, frame=reversed_rows)


def test_dataset_revision_participates_in_task_identity():
    base = DatasetSpec(
        dataset_id="same-name",
        target_columns=("y",),
        data_revision="sha256:aaa",
    )
    changed = DatasetSpec(
        dataset_id="same-name",
        target_columns=("y",),
        data_revision="sha256:bbb",
    )

    task_a = ForecastTaskSpec(task_id="revision-test", dataset=base, horizon=2)
    task_b = ForecastTaskSpec(task_id="revision-test", dataset=changed, horizon=2)

    assert task_a.fingerprint() != task_b.fingerprint()


def test_dataset_identity_columns_cannot_overlap_model_features():
    with pytest.raises(ValueError, match="separate from model features"):
        DatasetSpec(
            dataset_id="bad-schema",
            target_columns=("y",),
            time_column="y",
        )


def test_forecast_dataset_supports_explicit_series_keys():
    frame = pd.DataFrame(
        {
            "series": ["a", "a", "a", "b", "b", "b"],
            "time": [0, 1, 2, 0, 1, 2],
            "y": [1.0, 2.0, 3.0, 10.0, 11.0, 12.0],
            "region": ["north", "north", "north", "south", "south", "south"],
        }
    )
    spec = DatasetSpec(
        dataset_id="panel",
        target_columns=("y",),
        static_features=("region",),
        time_column="time",
        series_id_columns=("series",),
    )
    dataset = ForecastDataset(spec=spec, frame=frame)

    assert dataset.series_keys() == (("a",), ("b",))
    assert dataset.series_length(("b",)) == 3
    assert dataset.static_values(("a",)) == {"region": "north"}


def test_forecast_dataset_cached_series_index_preserves_interleaved_panel_order():
    source = pd.DataFrame(
        {
            "series": ["a", "b", "a", "b", "a", "b"],
            "time": [0, 0, 1, 1, 2, 2],
            "y": [1.0, 10.0, 2.0, 11.0, 3.0, 12.0],
        }
    )
    spec = DatasetSpec(
        dataset_id="interleaved-panel",
        target_columns=("y",),
        time_column="time",
        series_id_columns=("series",),
    )
    dataset = ForecastDataset(spec=spec, frame=source)

    # The dataset owns its copy and the cached positional index preserves
    # first-appearance key order plus within-series row order.
    source.loc[:, "series"] = "mutated"

    assert dataset.series_keys() == (("a",), ("b",))
    assert dataset.series_length(("a",)) == 3
    assert dataset.series_length(("b",)) == 3
    assert dataset.series_frame(("a",))["time"].tolist() == [0, 1, 2]
    assert dataset.series_frame(("a",))["y"].tolist() == [1.0, 2.0, 3.0]
    assert dataset.series_frame(("b",))["time"].tolist() == [0, 1, 2]
    assert dataset.series_frame(("b",))["y"].tolist() == [10.0, 11.0, 12.0]


def test_rolling_origin_protocol_enumerates_latest_n_windows():
    _, task = _rich_dataset_and_task()
    protocol = RollingOriginProtocol(stride=2, num_origins=3)

    origins = protocol.enumerate_origins(task, total_length=12)

    assert [origin.target_start_index for origin in origins] == [6, 8, 10]
    assert [origin.origin_id for origin in origins] == ["origin-6", "origin-8", "origin-10"]


def test_rolling_origin_protocol_supports_explicit_forward_start():
    _, task = _rich_dataset_and_task()
    protocol = RollingOriginProtocol(stride=3, first_target_start_index=4)

    origins = protocol.enumerate_origins(task, total_length=12)

    assert [origin.target_start_index for origin in origins] == [4, 7, 10]


def test_materialize_window_enforces_publication_lag_and_future_known_horizon():
    dataset, task = _rich_dataset_and_task()
    origin = ForecastOrigin(target_start_index=5)

    window = materialize_window(dataset, task, origin)

    assert window.context_bounds == (1, 5)
    assert window.target_bounds == (5, 7)
    assert window.origin.timestamp == "2026-01-01T05:00:00"
    assert list(window.history.columns) == ["y", "load", "calendar"]
    np.testing.assert_array_equal(window.history["y"].to_numpy(), np.array([1, 2, 3, 4]))
    assert window.history["load"].iloc[:2].notna().all()
    assert window.history["load"].iloc[-2:].isna().all()
    assert window.history_available["load"].tolist() == [True, True, False, False]
    np.testing.assert_array_equal(
        window.future_known["calendar"].to_numpy(),
        np.array([205, 206], dtype=np.float32),
    )
    np.testing.assert_array_equal(
        window.evaluation_target["y"].to_numpy(),
        np.array([5, 6], dtype=np.float32),
    )
    assert window.static_features == {"zone": "DE"}


def test_materialize_window_rejects_origin_timestamp_mismatch():
    dataset, task = _rich_dataset_and_task()
    origin = ForecastOrigin(
        target_start_index=5,
        timestamp="2026-01-01T04:00:00",
    )

    with pytest.raises(ValueError, match="timestamp does not match"):
        materialize_window(dataset, task, origin)


def test_forecast_request_physically_excludes_target_and_is_self_describing():
    dataset, task = _rich_dataset_and_task()
    window = materialize_window(dataset, task, ForecastOrigin(target_start_index=5))

    request = build_forecast_request(window, task)

    assert not hasattr(request, "evaluation_target")
    assert request.origin.target_start_index == 5
    assert request.origin.timestamp == "2026-01-01T05:00:00"
    assert request.horizon == 2
    assert request.target_columns == ("y",)
    assert request.past_covariates == ("load",)
    assert request.future_covariates == ("calendar",)
    assert request.static_feature_names == ("zone",)
    assert request.future_known.equals(window.future_known)
    assert request.history_available.equals(window.history_available)


def test_control_plane_windows_and_execution_plane_requests_stay_separate():
    dataset, task = _rich_dataset_and_task()
    protocol = RollingOriginProtocol(stride=2, num_origins=2)

    windows = list(iter_windows(dataset, task, protocol))
    requests = list(iter_requests(dataset, task, protocol))

    assert [window.origin.target_start_index for window in windows] == [6, 8]
    assert [request.origin.target_start_index for request in requests] == [6, 8]
    assert all(hasattr(window, "evaluation_target") for window in windows)
    assert all(not hasattr(request, "evaluation_target") for request in requests)
    assert [request.origin.timestamp for request in requests] == [
        "2026-01-01T06:00:00",
        "2026-01-01T08:00:00",
    ]


def test_protocol_runtime_preserves_panel_series_identity():
    frame = pd.DataFrame(
        {
            "series": ["a"] * 5 + ["b"] * 5,
            "time": list(range(5)) + list(range(5)),
            "y": [1.0, 2.0, 3.0, 4.0, 5.0, 10.0, 11.0, 12.0, 13.0, 14.0],
        }
    )
    spec = DatasetSpec(
        dataset_id="panel-runtime",
        target_columns=("y",),
        time_column="time",
        series_id_columns=("series",),
        data_revision="panel-v1",
    )
    task = ForecastTaskSpec(
        task_id="panel-task",
        dataset=spec,
        horizon=1,
        context_length=2,
    )
    dataset = ForecastDataset(spec=spec, frame=frame)

    requests = list(iter_requests(dataset, task, RollingOriginProtocol.single_holdout()))

    assert [(request.series_key, request.origin.target_start_index) for request in requests] == [
        (("a",), 4),
        (("b",), 4),
    ]
    assert [request.origin.timestamp for request in requests] == ["4", "4"]
    np.testing.assert_array_equal(
        requests[0].legacy_target_matrix(),
        np.array([[3.0], [4.0]], dtype=np.float32),
    )
    np.testing.assert_array_equal(
        requests[1].legacy_target_matrix(),
        np.array([[12.0], [13.0]], dtype=np.float32),
    )


def test_legacy_target_matrix_matches_existing_single_holdout_contract():
    full = make_fake_X(T=12, F=2, seed=7)
    frame = pd.DataFrame(full, columns=["a", "b"])
    spec = DatasetSpec(dataset_id="legacy", target_columns=("a", "b"))
    task = ForecastTaskSpec(task_id="legacy-task", dataset=spec, horizon=3)
    dataset = ForecastDataset(spec=spec, frame=frame)

    origin = RollingOriginProtocol.single_holdout().enumerate_origins(
        task, total_length=len(frame)
    )[0]
    window = materialize_window(dataset, task, origin)
    request = build_forecast_request(window, task)
    legacy_context = request.legacy_target_matrix()
    expected_context, expected_target = split_single_holdout(full, pred_len=3)

    np.testing.assert_allclose(legacy_context, expected_context)
    np.testing.assert_allclose(window.evaluation_target.to_numpy(), expected_target)


def test_legacy_target_matrix_refuses_to_drop_covariate_semantics():
    dataset, task = _rich_dataset_and_task()
    window = materialize_window(dataset, task, ForecastOrigin(target_start_index=5))
    request = build_forecast_request(window, task)

    with pytest.raises(ValueError, match="past covariates"):
        request.legacy_target_matrix()
