from __future__ import annotations

import pandas as pd
import pytest

from tsfm_lab.domains.electricity import (
    build_electricity_dataset,
    delivery_day_period_counts,
    electricity_dataset_content_fingerprint,
    validate_electricity_dataset_revision,
    validate_electricity_time_grid,
)
from tsfm_lab.tasks.dataset import DatasetSpec


def _spec(*, data_revision: str | None = None) -> DatasetSpec:
    return DatasetSpec(
        dataset_id="electricity-demo",
        target_columns=("price",),
        future_covariates=("load_forecast",),
        static_features=("zone",),
        time_column="timestamp",
        series_id_columns=("series",),
        frequency="15min",
        timezone="Europe/Berlin",
        data_revision=data_revision,
    )


def _frame(start: str, periods: int) -> pd.DataFrame:
    timestamps = pd.date_range(start, periods=periods, freq="15min", tz="Europe/Berlin")
    return pd.DataFrame(
        {
            "series": ["DE-LU"] * periods,
            "timestamp": timestamps,
            "price": [float(index) for index in range(periods)],
            "load_forecast": [1000.0 + index for index in range(periods)],
            "zone": ["DE-LU"] * periods,
        }
    )


def test_electricity_revision_is_bound_to_normalized_contents() -> None:
    dataset, manifest = build_electricity_dataset(_spec(), _frame("2026-01-01", 8))

    assert dataset.spec.data_revision == manifest.data_revision
    assert validate_electricity_dataset_revision(dataset) == manifest.revision_sha256

    changed = _frame("2026-01-01", 8)
    changed.loc[3, "price"] += 0.5
    changed_dataset, changed_manifest = build_electricity_dataset(_spec(), changed)

    assert changed_dataset.spec.data_revision != dataset.spec.data_revision
    assert changed_manifest.content_sha256 != manifest.content_sha256


def test_timestamp_mutation_changes_content_revision() -> None:
    frame = _frame("2026-01-01", 8)
    baseline, _ = build_electricity_dataset(_spec(), frame)

    shifted = frame.copy()
    shifted["timestamp"] = shifted["timestamp"] + pd.Timedelta(days=1)
    changed, _ = build_electricity_dataset(_spec(), shifted)

    assert changed.spec.data_revision != baseline.spec.data_revision


def test_repeated_normalization_is_deterministic() -> None:
    frame = _frame("2026-01-01", 8)
    first, first_manifest = build_electricity_dataset(
        _spec(),
        frame,
        normalization_version="dataset-v1",
    )
    second, second_manifest = build_electricity_dataset(
        _spec(),
        frame.copy(),
        normalization_version="dataset-v1",
    )

    assert first.spec.data_revision == second.spec.data_revision
    assert first_manifest.content_sha256 == second_manifest.content_sha256
    assert first_manifest.to_dict() == second_manifest.to_dict()


def test_electricity_content_fingerprint_is_independent_of_column_order() -> None:
    frame = _frame("2026-01-01", 8)
    left, _ = build_electricity_dataset(_spec(), frame)
    reordered = frame.loc[:, list(reversed(frame.columns))]
    right, _ = build_electricity_dataset(_spec(), reordered)

    assert electricity_dataset_content_fingerprint(left) == electricity_dataset_content_fingerprint(
        right
    )
    assert left.spec.data_revision == right.spec.data_revision


def test_declared_revision_must_match_actual_contents() -> None:
    with pytest.raises(ValueError, match="does not match normalized electricity"):
        build_electricity_dataset(
            _spec(data_revision="sha256:" + "0" * 64),
            _frame("2026-01-01", 8),
        )


def test_electricity_grid_requires_timezone_aware_timestamps() -> None:
    frame = _frame("2026-01-01", 8)
    frame["timestamp"] = frame["timestamp"].dt.tz_localize(None)

    with pytest.raises(ValueError, match="timezone-aware"):
        build_electricity_dataset(_spec(), frame)


def test_electricity_grid_rejects_missing_delivery_interval() -> None:
    frame = _frame("2026-01-01", 8).drop(index=3).reset_index(drop=True)

    with pytest.raises(ValueError, match="not contiguous"):
        build_electricity_dataset(_spec(), frame)


def test_electricity_grid_rejects_duplicate_delivery_timestamp() -> None:
    frame = _frame("2026-01-01", 8)
    duplicate = pd.concat([frame.iloc[:4], frame.iloc[[3]], frame.iloc[4:]], ignore_index=True)

    with pytest.raises(ValueError, match="contains duplicates"):
        build_electricity_dataset(_spec(), duplicate)


def test_delivery_day_period_counts_handle_dst_short_and_long_days() -> None:
    spring = pd.date_range(
        "2026-03-29 00:00",
        "2026-03-30 00:00",
        freq="15min",
        tz="Europe/Berlin",
        inclusive="left",
    )
    fall = pd.date_range(
        "2026-10-25 00:00",
        "2026-10-26 00:00",
        freq="15min",
        tz="Europe/Berlin",
        inclusive="left",
    )

    assert len(spring) == 92
    assert len(fall) == 100

    for timestamps, delivery_day, expected in (
        (spring, "2026-03-29", 92),
        (fall, "2026-10-25", 100),
    ):
        frame = pd.DataFrame(
            {
                "series": ["DE-LU"] * len(timestamps),
                "timestamp": timestamps,
                "price": [float(index) for index in range(len(timestamps))],
                "load_forecast": [1000.0] * len(timestamps),
                "zone": ["DE-LU"] * len(timestamps),
            }
        )
        dataset, _ = build_electricity_dataset(_spec(), frame)
        counts = delivery_day_period_counts(dataset)
        assert counts[(("DE-LU",), delivery_day)] == expected
        validate_electricity_time_grid(dataset)


def test_normalization_version_is_part_of_content_revision() -> None:
    frame = _frame("2026-01-01", 8)
    first, _ = build_electricity_dataset(_spec(), frame, normalization_version="1")
    second, _ = build_electricity_dataset(_spec(), frame, normalization_version="2")

    assert first.spec.data_revision != second.spec.data_revision


def test_source_artifact_digests_are_provenance_not_content_identity() -> None:
    frame = _frame("2026-01-01", 8)
    digest_a = "a" * 64
    digest_b = "b" * 64
    first, first_manifest = build_electricity_dataset(
        _spec(),
        frame,
        source_artifact_digests=(digest_b, digest_a, digest_a),
    )
    second, second_manifest = build_electricity_dataset(
        _spec(),
        frame.copy(),
        source_artifact_digests=("c" * 64,),
    )

    assert first_manifest.source_artifact_digests == (digest_a, digest_b)
    assert first.spec.data_revision == first_manifest.data_revision
    assert second.spec.data_revision == second_manifest.data_revision
    assert first.spec.data_revision == second.spec.data_revision
    assert first_manifest.source_artifact_digests != second_manifest.source_artifact_digests


def test_semantic_input_digest_changes_dataset_revision() -> None:
    frame = _frame("2026-01-01", 8)
    first, first_manifest = build_electricity_dataset(
        _spec(),
        frame,
        semantic_input_digests=("a" * 64,),
    )
    second, second_manifest = build_electricity_dataset(
        _spec(),
        frame.copy(),
        semantic_input_digests=("b" * 64,),
    )

    assert first_manifest.content_sha256 == second_manifest.content_sha256
    assert first_manifest.semantic_input_digests != second_manifest.semantic_input_digests
    assert first.spec.data_revision != second.spec.data_revision
    assert first_manifest.revision_sha256 != second_manifest.revision_sha256


def test_revision_validation_requires_same_semantic_input_assets() -> None:
    semantic_digest = "a" * 64
    dataset, manifest = build_electricity_dataset(
        _spec(),
        _frame("2026-01-01", 8),
        semantic_input_digests=(semantic_digest,),
    )

    assert (
        validate_electricity_dataset_revision(
            dataset,
            semantic_input_digests=(semantic_digest,),
        )
        == manifest.revision_sha256
    )
    with pytest.raises(ValueError, match="semantic input assets"):
        validate_electricity_dataset_revision(dataset)
