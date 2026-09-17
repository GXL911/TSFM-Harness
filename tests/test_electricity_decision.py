from __future__ import annotations

import pandas as pd
import pytest

from tsfm_lab.domains.electricity.decision import (
    ElectricityDayAheadDecision,
    electricity_snapshot_archive_fingerprint,
    select_latest_feature_snapshots,
    snapshot_selection_fingerprint,
)


def _decision() -> ElectricityDayAheadDecision:
    return ElectricityDayAheadDecision.from_cutoff(
        bidding_zone="DE-LU",
        delivery_day="2026-01-02",
        market_timezone="Europe/Berlin",
        information_cutoff="2026-01-01T12:00:00+01:00",
    )


def _valid_times() -> pd.DatetimeIndex:
    return pd.date_range(
        "2026-01-02 00:00",
        periods=2,
        freq="15min",
        tz="Europe/Berlin",
    )


def _archive() -> pd.DataFrame:
    valid_times = _valid_times()
    return pd.DataFrame(
        [
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_times[0],
                "as_of": "2026-01-01T09:00:00Z",
                "value": 100.0,
                "source_revision": "load-0900",
            },
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_times[0],
                "as_of": "2026-01-01T10:55:00Z",
                "value": 101.0,
                "source_revision": "load-1055",
            },
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_times[0],
                "as_of": "2026-01-01T11:05:00Z",
                "value": 999.0,
                "source_revision": "post-cutoff",
            },
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_times[1],
                "as_of": "2026-01-01T10:50:00Z",
                "value": 102.0,
                "source_revision": "load-1050",
            },
        ]
    )


def test_decision_normalizes_cutoff_to_utc_and_fingerprints_semantics() -> None:
    first = _decision()
    same = ElectricityDayAheadDecision.from_cutoff(
        bidding_zone="DE-LU",
        delivery_day="2026-01-02",
        market_timezone="Europe/Berlin",
        information_cutoff="2026-01-01T11:00:00Z",
    )
    changed = ElectricityDayAheadDecision.from_cutoff(
        bidding_zone="DE-LU",
        delivery_day="2026-01-02",
        market_timezone="Europe/Berlin",
        information_cutoff="2026-01-01T11:15:00Z",
    )

    assert first.information_cutoff_utc == "2026-01-01T11:00:00+00:00"
    assert first.fingerprint() == same.fingerprint()
    assert first.fingerprint() != changed.fingerprint()


def test_snapshot_archive_fingerprint_is_row_order_independent() -> None:
    archive = _archive()
    reordered = archive.sample(frac=1.0, random_state=7).reset_index(drop=True)

    assert electricity_snapshot_archive_fingerprint(archive) == electricity_snapshot_archive_fingerprint(
        reordered
    )


def test_snapshot_archive_fingerprint_changes_with_semantic_revision() -> None:
    archive = _archive()
    changed = archive.copy()
    changed.loc[0, "value"] += 0.25

    assert electricity_snapshot_archive_fingerprint(archive) != electricity_snapshot_archive_fingerprint(
        changed
    )


def test_latest_snapshot_not_later_than_cutoff_is_selected() -> None:
    valid_times = _valid_times()
    selected = select_latest_feature_snapshots(
        _archive(),
        _decision(),
        feature_names=("load_forecast",),
        valid_times=valid_times,
    )

    assert [item.value for item in selected] == [101.0, 102.0]
    assert [item.source_revision for item in selected] == ["load-1055", "load-1050"]
    assert all(item.as_of <= _decision().information_cutoff for item in selected)


def test_snapshot_exactly_at_cutoff_is_visible() -> None:
    valid_time = _valid_times()[0]
    snapshots = pd.DataFrame(
        [
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_time,
                "as_of": "2026-01-01T11:00:00Z",
                "value": 100.0,
                "source_revision": "at-cutoff",
            }
        ]
    )

    selected = select_latest_feature_snapshots(
        snapshots,
        _decision(),
        feature_names=("load_forecast",),
        valid_times=(valid_time,),
    )

    assert selected[0].source_revision == "at-cutoff"


def test_only_post_cutoff_snapshot_fails_closed() -> None:
    valid_time = _valid_times()[0]
    snapshots = pd.DataFrame(
        [
            {
                "bidding_zone": "DE-LU",
                "feature": "wind_forecast",
                "valid_time": valid_time,
                "as_of": "2026-01-01T12:00:00Z",
                "value": 55.0,
                "source_revision": "late-wind",
            }
        ]
    )

    with pytest.raises(ValueError, match="no cutoff-safe snapshot"):
        select_latest_feature_snapshots(
            snapshots,
            _decision(),
            feature_names=("wind_forecast",),
            valid_times=(valid_time,),
        )


def test_missing_required_feature_snapshot_fails_closed() -> None:
    valid_times = _valid_times()
    snapshots = pd.DataFrame(
        [
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_times[0],
                "as_of": "2026-01-01T10:00:00Z",
                "value": 100.0,
                "source_revision": "load",
            }
        ]
    )

    with pytest.raises(ValueError, match="no cutoff-safe snapshot"):
        select_latest_feature_snapshots(
            snapshots,
            _decision(),
            feature_names=("load_forecast",),
            valid_times=valid_times,
        )


def test_duplicate_latest_revision_is_ambiguous() -> None:
    valid_time = _valid_times()[0]
    snapshots = pd.DataFrame(
        [
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_time,
                "as_of": "2026-01-01T10:30:00Z",
                "value": 100.0,
                "source_revision": "a",
            },
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_time,
                "as_of": "2026-01-01T10:30:00Z",
                "value": 101.0,
                "source_revision": "b",
            },
        ]
    )

    with pytest.raises(ValueError, match="ambiguous"):
        select_latest_feature_snapshots(
            snapshots,
            _decision(),
            feature_names=("load_forecast",),
            valid_times=(valid_time,),
        )


def test_snapshot_selection_fingerprint_includes_provenance_evidence() -> None:
    valid_time = _valid_times()[0]
    snapshots = pd.DataFrame(
        [
            {
                "bidding_zone": "DE-LU",
                "feature": "load_forecast",
                "valid_time": valid_time,
                "as_of": "2026-01-01T10:30:00Z",
                "value": 100.0,
                "source_revision": "source-a",
            }
        ]
    )
    selected = select_latest_feature_snapshots(
        snapshots,
        _decision(),
        feature_names=("load_forecast",),
        valid_times=(valid_time,),
    )

    fingerprint = snapshot_selection_fingerprint(_decision(), selected)
    changed_source = (
        selected[0].__class__(
            **{**selected[0].to_dict(), "source_revision": "source-b"}
        ),
    )

    assert len(fingerprint) == 64
    assert fingerprint != snapshot_selection_fingerprint(_decision(), changed_source)
