from __future__ import annotations

import pandas as pd
import pytest

from tsfm_lab.domains.electricity import (
    ElectricityDayAheadDecision,
    build_electricity_dataset,
    electricity_snapshot_archive_fingerprint,
)
from tsfm_lab.domains.electricity.compile import (
    compile_electricity_day_ahead_request,
)
from tsfm_lab.tasks.dataset import DatasetSpec


def _decision(
    delivery_day: str,
    *,
    cutoff: str,
) -> ElectricityDayAheadDecision:
    return ElectricityDayAheadDecision.from_cutoff(
        bidding_zone="DE-LU",
        delivery_day=delivery_day,
        market_timezone="Europe/Berlin",
        information_cutoff=cutoff,
    )


def _raw_frame(start: str, end: str) -> pd.DataFrame:
    timestamps = pd.date_range(
        start,
        end,
        freq="15min",
        tz="Europe/Berlin",
        inclusive="left",
    )
    return pd.DataFrame(
        {
            "series": ["DE-LU"] * len(timestamps),
            "timestamp": timestamps,
            "price": [50.0 + index / 100.0 for index in range(len(timestamps))],
            "actual_load": [40_000.0 + index for index in range(len(timestamps))],
            "load_forecast": [0.0] * len(timestamps),
            "calendar": [float(ts.hour) for ts in timestamps],
            "zone": ["DE-LU"] * len(timestamps),
        }
    )


def _spec() -> DatasetSpec:
    return DatasetSpec(
        dataset_id="de-lu-day-ahead-demo",
        target_columns=("price",),
        past_covariates=("actual_load",),
        future_covariates=("load_forecast", "calendar"),
        static_features=("zone",),
        frequency="15min",
        timezone="Europe/Berlin",
        time_column="timestamp",
        series_id_columns=("series",),
    )


def _snapshots_for_day(
    delivery_day: str,
    *,
    cutoff_utc: str,
) -> tuple[pd.DataFrame, dict[pd.Timestamp, float]]:
    local_start = pd.Timestamp(delivery_day, tz="Europe/Berlin")
    local_end = local_start + pd.DateOffset(days=1)
    valid_times = pd.date_range(
        local_start,
        local_end,
        freq="15min",
        inclusive="left",
    )
    cutoff = pd.Timestamp(cutoff_utc)
    rows: list[dict[str, object]] = []
    selected_values: dict[pd.Timestamp, float] = {}
    for index, valid_time in enumerate(valid_times):
        value = 45_000.0 + index
        selected_values[valid_time.tz_convert("UTC")] = value
        rows.append(
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_time,
                "as_of": cutoff - pd.Timedelta(minutes=30),
                "value": value,
                "source_revision": f"safe-{index}",
            }
        )
        rows.append(
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_time,
                "as_of": cutoff + pd.Timedelta(minutes=5),
                "value": value + 10_000.0,
                "source_revision": f"late-{index}",
            }
        )
    return pd.DataFrame(rows), selected_values


def _bound_fixture(
    *,
    start: str,
    end: str,
    delivery_day: str,
    cutoff_utc: str,
):
    frame = _raw_frame(start, end)
    snapshots, selected = _snapshots_for_day(delivery_day, cutoff_utc=cutoff_utc)
    local_days = frame["timestamp"].dt.strftime("%Y-%m-%d")
    for index, timestamp in frame.loc[local_days.eq(delivery_day), "timestamp"].items():
        frame.loc[index, "load_forecast"] = selected[pd.Timestamp(timestamp).tz_convert("UTC")]

    archive_digest = electricity_snapshot_archive_fingerprint(snapshots)
    dataset, manifest = build_electricity_dataset(
        _spec(),
        frame,
        semantic_input_digests=(archive_digest,),
    )
    return dataset, manifest, snapshots


def _compile_regular_day(*, cutoff: str = "2026-01-01T12:00:00+01:00"):
    dataset, manifest, snapshots = _bound_fixture(
        start="2026-01-01 00:00",
        end="2026-01-03 00:00",
        delivery_day="2026-01-02",
        cutoff_utc=str(pd.Timestamp(cutoff).tz_convert("UTC")),
    )
    decision = _decision("2026-01-02", cutoff=cutoff)
    result = compile_electricity_day_ahead_request(
        dataset,
        manifest,
        decision,
        base_task_id="de-lu-day-ahead",
        series_key=("DE-LU",),
        snapshots=snapshots,
        snapshot_features=("load_forecast",),
        deterministic_future_features=("calendar",),
        observed_publication_delays={"actual_load": "15min"},
        context_length=96,
    )
    return result, dataset, manifest, snapshots


def test_compiler_builds_canonical_request_with_cutoff_safe_visibility() -> None:
    result, _, _, _ = _compile_regular_day()

    assert result.task.horizon == 96
    assert result.request.horizon == 96
    assert result.request.task_fingerprint == result.task.fingerprint()
    assert result.effective_history_lag_steps == (("actual_load", 48),)
    assert result.request.history_available["actual_load"].iloc[-48:].eq(False).all()
    assert result.request.history_available["actual_load"].iloc[:-48].all()
    assert result.request.history_available["price"].all()
    assert len(result.selected_snapshots) == 96
    assert len(result.snapshot_selection_sha256) == 64

    selected_values = [item.value for item in result.selected_snapshots]
    assert result.request.future_known["load_forecast"].tolist() == selected_values


def test_compiler_rejects_snapshot_archive_not_bound_to_dataset_revision() -> None:
    result, dataset, _, snapshots = _compile_regular_day()
    assert result.snapshot_archive_sha256 is not None

    unbound_dataset, unbound_manifest = build_electricity_dataset(
        _spec(),
        dataset.frame,
    )
    decision = _decision("2026-01-02", cutoff="2026-01-01T12:00:00+01:00")

    with pytest.raises(ValueError, match="not bound into the electricity dataset revision"):
        compile_electricity_day_ahead_request(
            unbound_dataset,
            unbound_manifest,
            decision,
            base_task_id="de-lu-day-ahead",
            series_key=("DE-LU",),
            snapshots=snapshots,
            snapshot_features=("load_forecast",),
            deterministic_future_features=("calendar",),
            observed_publication_delays={"actual_load": "15min"},
            context_length=96,
        )


def test_compiler_rejects_future_known_values_that_do_not_match_safe_snapshot() -> None:
    _, dataset, manifest, snapshots = _compile_regular_day()
    tampered = dataset.frame.copy()
    delivery_mask = tampered["timestamp"].dt.strftime("%Y-%m-%d").eq("2026-01-02")
    first_index = tampered.index[delivery_mask][0]
    tampered.loc[first_index, "load_forecast"] += 1.0

    archive_digest = electricity_snapshot_archive_fingerprint(snapshots)
    changed_dataset, changed_manifest = build_electricity_dataset(
        _spec(),
        tampered,
        semantic_input_digests=(archive_digest,),
    )
    assert changed_manifest.data_revision != manifest.data_revision
    decision = _decision("2026-01-02", cutoff="2026-01-01T12:00:00+01:00")

    with pytest.raises(ValueError, match="does not match the latest cutoff-safe snapshot"):
        compile_electricity_day_ahead_request(
            changed_dataset,
            changed_manifest,
            decision,
            base_task_id="de-lu-day-ahead",
            series_key=("DE-LU",),
            snapshots=snapshots,
            snapshot_features=("load_forecast",),
            deterministic_future_features=("calendar",),
            observed_publication_delays={"actual_load": "15min"},
            context_length=96,
        )


def test_exact_cutoff_is_bound_into_task_identity_even_when_visible_bytes_do_not_change() -> None:
    first, dataset, manifest, snapshots = _compile_regular_day(
        cutoff="2026-01-01T12:00:00+01:00"
    )
    second_decision = _decision(
        "2026-01-02",
        cutoff="2026-01-01T12:05:00+01:00",
    )
    second = compile_electricity_day_ahead_request(
        dataset,
        manifest,
        second_decision,
        base_task_id="de-lu-day-ahead",
        series_key=("DE-LU",),
        snapshots=snapshots,
        snapshot_features=("load_forecast",),
        deterministic_future_features=("calendar",),
        observed_publication_delays={"actual_load": "15min"},
        context_length=96,
    )

    assert first.effective_history_lag_steps == second.effective_history_lag_steps
    assert first.request.future_known.equals(second.request.future_known)
    assert first.task.fingerprint() != second.task.fingerprint()
    assert first.request.task_fingerprint != second.request.task_fingerprint


@pytest.mark.parametrize(
    ("start", "end", "delivery_day", "cutoff", "expected_horizon"),
    (
        (
            "2026-03-28 00:00",
            "2026-03-30 00:00",
            "2026-03-29",
            "2026-03-28T12:00:00+01:00",
            92,
        ),
        (
            "2026-10-24 00:00",
            "2026-10-26 00:00",
            "2026-10-25",
            "2026-10-24T12:00:00+02:00",
            100,
        ),
    ),
)
def test_compiler_uses_exact_dst_delivery_day_horizon(
    start: str,
    end: str,
    delivery_day: str,
    cutoff: str,
    expected_horizon: int,
) -> None:
    dataset, manifest, snapshots = _bound_fixture(
        start=start,
        end=end,
        delivery_day=delivery_day,
        cutoff_utc=str(pd.Timestamp(cutoff).tz_convert("UTC")),
    )
    result = compile_electricity_day_ahead_request(
        dataset,
        manifest,
        _decision(delivery_day, cutoff=cutoff),
        base_task_id="de-lu-day-ahead",
        series_key=("DE-LU",),
        snapshots=snapshots,
        snapshot_features=("load_forecast",),
        deterministic_future_features=("calendar",),
        observed_publication_delays={"actual_load": "15min"},
        context_length=96,
    )

    assert result.task.horizon == expected_horizon
    assert result.request.horizon == expected_horizon
    assert len(result.window.evaluation_target) == expected_horizon


def test_compiler_requires_explicit_future_feature_classification() -> None:
    _, dataset, manifest, snapshots = _compile_regular_day()
    decision = _decision("2026-01-02", cutoff="2026-01-01T12:00:00+01:00")

    with pytest.raises(ValueError, match="every future covariate must be classified"):
        compile_electricity_day_ahead_request(
            dataset,
            manifest,
            decision,
            base_task_id="de-lu-day-ahead",
            series_key=("DE-LU",),
            snapshots=snapshots,
            snapshot_features=("load_forecast",),
            deterministic_future_features=(),
            observed_publication_delays={"actual_load": "15min"},
            context_length=96,
        )
