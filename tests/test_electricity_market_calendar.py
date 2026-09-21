from __future__ import annotations

import pandas as pd
import pytest

from tsfm_lab.domains.electricity.market import (
    DE_LU_DAY_AHEAD_SCOPE,
    day_ahead_decision_for_delivery_day,
    delivery_day_calendar,
    market_calendar,
    market_regime_for_delivery_day,
)


def test_de_lu_scope_and_regime_boundary_are_explicit():
    scope = DE_LU_DAY_AHEAD_SCOPE

    assert scope.bidding_zone == "DE-LU"
    assert scope.market_timezone == "Europe/Berlin"
    assert scope.decision_cutoff_local_time == "12:00"
    assert scope.target_feature == "day_ahead_price"
    assert scope.target_unit == "EUR/MWh"

    hourly = market_regime_for_delivery_day(scope, "2025-09-30")
    quarter_hourly = market_regime_for_delivery_day(scope, "2025-10-01")
    assert hourly.regime_id == "de_lu_sdac_h60"
    assert hourly.mtu_minutes == 60
    assert quarter_hourly.regime_id == "de_lu_sdac_m15"
    assert quarter_hourly.mtu_minutes == 15

    with pytest.raises(ValueError, match="predates scope start"):
        market_regime_for_delivery_day(scope, "2018-09-30")


def test_hourly_market_days_derive_23_24_25_periods_from_timezone():
    scope = DE_LU_DAY_AHEAD_SCOPE

    normal = delivery_day_calendar(scope, "2019-01-15")
    spring = delivery_day_calendar(scope, "2019-03-31")
    autumn = delivery_day_calendar(scope, "2019-10-27")

    assert len(normal) == 24
    assert len(spring) == 23
    assert len(autumn) == 25
    assert set(normal["mtu_minutes"]) == {60}


def test_quarter_hour_market_days_derive_92_96_100_periods_from_timezone():
    scope = DE_LU_DAY_AHEAD_SCOPE

    normal = delivery_day_calendar(scope, "2026-01-15")
    spring = delivery_day_calendar(scope, "2026-03-29")
    autumn = delivery_day_calendar(scope, "2026-10-25")

    assert len(normal) == 96
    assert len(spring) == 92
    assert len(autumn) == 100
    assert set(normal["mtu_minutes"]) == {15}


def test_autumn_dst_repeated_local_clock_is_disambiguated_by_offset():
    calendar = delivery_day_calendar(DE_LU_DAY_AHEAD_SCOPE, "2026-10-25")
    two_oclock = calendar.loc[
        calendar["delivery_start_local"].str.startswith("2026-10-25T02:00:00")
    ]

    assert len(two_oclock) == 2
    assert set(two_oclock["utc_offset_minutes"]) == {60, 120}
    starts = list(two_oclock["delivery_start_utc"])
    assert starts[1] - starts[0] == pd.Timedelta(hours=1)


def test_day_ahead_cutoff_uses_market_local_noon_with_dst_conversion():
    winter = day_ahead_decision_for_delivery_day(
        DE_LU_DAY_AHEAD_SCOPE,
        "2026-01-15",
    )
    summer = day_ahead_decision_for_delivery_day(
        DE_LU_DAY_AHEAD_SCOPE,
        "2026-07-15",
    )

    assert winter.information_cutoff.isoformat() == "2026-01-14T11:00:00+00:00"
    assert summer.information_cutoff.isoformat() == "2026-07-14T10:00:00+00:00"


def test_regime_boundary_calendar_preserves_each_days_native_mtu():
    calendar = market_calendar(
        DE_LU_DAY_AHEAD_SCOPE,
        start_delivery_day="2025-09-30",
        end_delivery_day="2025-10-01",
    )

    by_day = calendar.groupby("delivery_day", sort=True).size().to_dict()
    assert by_day == {"2025-09-30": 24, "2025-10-01": 96}
    assert set(
        calendar.loc[calendar["delivery_day"].eq("2025-09-30"), "regime_id"]
    ) == {"de_lu_sdac_h60"}
    assert set(
        calendar.loc[calendar["delivery_day"].eq("2025-10-01"), "regime_id"]
    ) == {"de_lu_sdac_m15"}


def test_delivery_periods_are_strictly_contiguous_in_utc():
    calendar = delivery_day_calendar(DE_LU_DAY_AHEAD_SCOPE, "2026-03-29")
    starts = calendar["delivery_start_utc"]
    assert starts.is_monotonic_increasing
    assert starts.is_unique
    deltas = starts.diff().iloc[1:]
    assert bool((deltas == pd.Timedelta(minutes=15)).all())
    assert list(calendar["period_index"]) == list(range(1, 93))
