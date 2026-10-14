from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from tsfm_lab.domains.electricity.smard import normalize_smard_day_ahead_prices


_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "smard"


def test_real_h60_dst_short_closes_to_23_native_periods():
    normalized, evidence = normalize_smard_day_ahead_prices(
        _FIXTURES / "smard_h60_dst_short_2025-03-30.csv"
    )

    assert len(normalized) == 23
    assert evidence.raw_row_count == 92
    assert evidence.h60_presentation_rows == 92
    assert evidence.h60_native_periods == 23
    assert evidence.m15_native_periods == 0
    assert set(normalized["mtu_minutes"]) == {60}
    assert set(normalized["regime_id"]) == {"de_lu_sdac_h60"}


def test_real_h60_dst_long_preserves_both_repeated_local_hours():
    normalized, evidence = normalize_smard_day_ahead_prices(
        _FIXTURES / "smard_h60_dst_long_2024-10-27.csv"
    )

    assert len(normalized) == 25
    assert evidence.raw_row_count == 100
    assert evidence.h60_native_periods == 25

    local = normalized["delivery_start_utc"].dt.tz_convert("Europe/Berlin")
    repeated = normalized.loc[local.dt.hour.eq(2)]
    assert len(repeated) == 2
    assert list(repeated["day_ahead_price"]) == [82.23, 80.43]
    assert list(repeated["delivery_start_utc"].astype(str)) == [
        "2024-10-27 00:00:00+00:00",
        "2024-10-27 01:00:00+00:00",
    ]


def test_real_m15_dst_long_and_short_preserve_physical_day_lengths():
    autumn, autumn_evidence = normalize_smard_day_ahead_prices(
        _FIXTURES / "smard_m15_dst_long_2025-10-26.csv"
    )
    spring, spring_evidence = normalize_smard_day_ahead_prices(
        _FIXTURES / "smard_m15_dst_short_2026-03-29.csv"
    )

    assert len(autumn) == 100
    assert len(spring) == 92
    assert autumn_evidence.m15_native_periods == 100
    assert spring_evidence.m15_native_periods == 92
    assert set(autumn["mtu_minutes"]) == {15}
    assert set(spring["mtu_minutes"]) == {15}


def test_real_regime_boundary_collapses_h60_then_switches_to_m15_one_to_one():
    normalized, evidence = normalize_smard_day_ahead_prices(
        _FIXTURES / "smard_regime_boundary_2025-09-30_2025-10-01.csv"
    )

    assert len(normalized) == 5
    assert evidence.raw_row_count == 8
    assert evidence.h60_presentation_rows == 4
    assert evidence.h60_native_periods == 1
    assert evidence.m15_presentation_rows == 4
    assert evidence.m15_native_periods == 4
    assert list(normalized["regime_id"]) == [
        "de_lu_sdac_h60",
        "de_lu_sdac_m15",
        "de_lu_sdac_m15",
        "de_lu_sdac_m15",
        "de_lu_sdac_m15",
    ]
    assert list(normalized["day_ahead_price"]) == [92.54, 102.60, 92.24, 86.03, 85.39]


def test_h60_disagreement_fails_closed_instead_of_averaging(tmp_path):
    source = pd.read_csv(
        _FIXTURES / "smard_h60_dst_short_2025-03-30.csv",
        sep=";",
        dtype=str,
        keep_default_na=False,
    )
    source.loc[1, "Germany/Luxembourg [€/MWh] Original resolutions"] = "999.99"
    path = tmp_path / "bad_h60.csv"
    source.to_csv(path, sep=";", index=False)

    with pytest.raises(ValueError, match="refusing to average"):
        normalize_smard_day_ahead_prices(path)


def test_ambiguous_fallback_slice_fails_closed(tmp_path):
    source = pd.read_csv(
        _FIXTURES / "smard_h60_dst_long_2024-10-27.csv",
        sep=";",
        dtype=str,
        keep_default_na=False,
    )
    repeated_only = source.loc[
        source["Start date"].isin(
            [
                "Oct 27, 2024 2:00 AM",
                "Oct 27, 2024 2:15 AM",
                "Oct 27, 2024 2:30 AM",
                "Oct 27, 2024 2:45 AM",
            ]
        )
    ].iloc[:4]
    path = tmp_path / "ambiguous_fold.csv"
    repeated_only.to_csv(path, sep=";", index=False)

    with pytest.raises(ValueError, match="physically ambiguous"):
        normalize_smard_day_ahead_prices(path)


def test_partial_native_h60_slice_fails_closed(tmp_path):
    source = pd.read_csv(
        _FIXTURES / "smard_h60_dst_short_2025-03-30.csv",
        sep=";",
        dtype=str,
        keep_default_na=False,
    )
    partial = source.iloc[1:4]
    path = tmp_path / "partial_hour.csv"
    partial.to_csv(path, sep=";", index=False)

    with pytest.raises(ValueError, match="inside a native market MTU"):
        normalize_smard_day_ahead_prices(path)


def test_end_label_is_validated_as_wall_clock_label_not_physical_endpoint(tmp_path):
    source = pd.read_csv(
        _FIXTURES / "smard_h60_dst_short_2025-03-30.csv",
        sep=";",
        dtype=str,
        keep_default_na=False,
    )
    source.loc[7, "End date"] = "Mar 30, 2025 3:00 AM"
    path = tmp_path / "bad_end_label.csv"
    source.to_csv(path, sep=";", index=False)

    with pytest.raises(ValueError, match="wall-clock label space"):
        normalize_smard_day_ahead_prices(path)


def test_missing_target_price_fails_closed(tmp_path):
    source = pd.read_csv(
        _FIXTURES / "smard_m15_dst_short_2026-03-29.csv",
        sep=";",
        dtype=str,
        keep_default_na=False,
    )
    source.loc[0, "Germany/Luxembourg [€/MWh] Original resolutions"] = "-"
    path = tmp_path / "missing_price.csv"
    source.to_csv(path, sep=";", index=False)

    with pytest.raises(ValueError, match="is missing"):
        normalize_smard_day_ahead_prices(path)
