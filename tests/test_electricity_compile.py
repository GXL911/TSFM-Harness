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


def _snapshot_archive(
    valid_times: pd.Series,
    *,
    cutoff_utc: str,
) -> tuple[pd.DataFrame, dict[pd.Timestamp, float]]:
    cutoff = pd.Timestamp(cutoff_utc)
    rows: list[dict[str, object]] = []
    selected_values: dict[pd.Timestamp, float] = {}
    for index, valid_time in enumerate(valid_times):
        timestamp = pd.Timestamp(valid_time)
        value = 45_000.0 + index
        selected_values[timestamp.tz_convert("UTC")] = value
        rows.append(
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": timestamp,
                "as_of": cutoff - pd.Timedelta(minutes=1),
                "value": value,
                "source_revision": f"safe-{index}",
            }
        )
        rows.append(
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": timestamp,
                "as_of": cutoff + pd.Timedelta(minutes=1),
                "value": value + 10_000.0,
                "source_revision": f"late-{index}",
            }
        )
    return pd.DataFrame(rows), selected_values


def _bound_fixture(
    *,
    start: str,
    end: str,
    cutoff_utc: str,
):
    frame = _raw_frame(start, end)
    snapshots, selected = _snapshot_archive(
        frame["timestamp"],
        cutoff_utc=cutoff_utc,
    )
    for index, timestamp in frame["timestamp"].items():
        frame.loc[index, "load_forecast"] = selected[pd.Timestamp(timestamp).tz_convert("UTC")]

    archive_digest = electricity_snapshot_archive_fingerprint(snapshots)
    dataset, manifest = build_electricity_dataset(
        _spec(),
        frame,
        semantic_input_digests=(archive_digest,),
    )
    return dataset, manifest, snapshots


def _compile_regular_day(*, cutoff: str = "2026-01-01T12:00:00+01:00"):
    first_cutoff_utc = str(
        pd.Timestamp("2026-01-01T12:00:00+01:00").tz_convert("UTC")
    )
    dataset, manifest, snapshots = _bound_fixture(
        start="2026-01-01 00:00",
        end="2026-01-03 00:00",
        cutoff_utc=first_cutoff_utc,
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
    assert result.source_publication_delay_ns == (("actual_load", 15 * 60 * 10**9),)
    assert result.effective_history_lag_steps == (("actual_load", 48),)
    assert result.request.history_available["actual_load"].iloc[-48:].eq(False).all()
    assert result.request.history_available["actual_load"].iloc[:-48].all()
    assert result.request.history_available["price"].all()

    # One full 96-row history plus the 96 target intervals are provenance checked.
    assert len(result.selected_snapshots) == 192
    assert all("late-" not in item.source_revision for item in result.selected_snapshots)
    assert len(result.snapshot_selection_sha256) == 64

    target_selected = [item.value for item in result.selected_snapshots[-96:]]
    assert result.request.future_known["load_forecast"].tolist() == target_selected
    assert result.request.future_known["calendar"].tolist() == [
        float(hour) for hour in range(24) for _ in range(4)
    ]

    # Evaluation target truth never crosses into ForecastRequest.
    assert "price" not in result.request.future_known.columns
    assert len(result.window.evaluation_target) == 96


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


def test_compiler_rejects_model_visible_snapshot_value_mismatch_in_history_or_future() -> None:
    _, dataset, manifest, snapshots = _compile_regular_day()
    tampered = dataset.frame.copy()
    tampered.loc[10, "load_forecast"] += 1.0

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


def test_exact_cutoff_is_bound_into_task_identity_when_visible_inputs_do_not_change() -> None:
    first, dataset, manifest, snapshots = _compile_regular_day(
        cutoff="2026-01-01T12:00:00+01:00"
    )
    second_decision = _decision(
        "2026-01-02",
        cutoff="2026-01-01T12:00:30+01:00",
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
    cutoff_utc = str(pd.Timestamp(cutoff).tz_convert("UTC"))
    dataset, manifest, snapshots = _bound_fixture(
        start=start,
        end=end,
        cutoff_utc=cutoff_utc,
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
    assert len(result.selected_snapshots) == 96 + expected_horizon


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
