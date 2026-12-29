"""Nothing after the cutoff may reach a feature, and clock changes must not shift one."""

import numpy as np
import pandas as pd
import pytest
from conftest import on, scramble_after_cutoff

from elec_fr.api import DataError
from elec_fr.features import build_features, by_day_and_hour, require_complete

TARGETS = [
    "2025-07-16",  # ordinary day
    "2025-03-30",  # 23 hours
    "2025-03-31",  # cutoff on the 23-hour day
    "2025-10-26",  # 25 hours
    "2025-10-27",
    "2025-10-28",  # last known day has 25 hours
]


@pytest.mark.parametrize("target", TARGETS)
def test_values_after_the_cutoff_change_no_feature(hours, target):
    rows = on(hours, target)
    before = build_features(hours)[rows]
    after = build_features(scramble_after_cutoff(hours, target))[rows]
    assert before.notna().all(axis=None)
    pd.testing.assert_frame_equal(before, after)


def test_the_last_day_before_the_cutoff_is_used(hours):
    """Without this, the leakage test would also pass with features that use nothing."""
    changed = hours.copy()
    changed.loc[on(hours, "2025-07-14"), "demand_mw"] += 1_000
    rows = on(hours, "2025-07-16")
    difference = (build_features(changed) - build_features(hours))[rows]
    assert np.allclose(difference["demand_2d"], 1_000)
    assert np.allclose(difference["day_demand_2d"], 1_000)


def test_a_gap_just_before_the_cutoff_is_never_filled_from_after_it(hours):
    gap = on(hours, "2025-07-14") & (hours["local_hour"] == 23)
    hours.loc[gap, "demand_mw"] = np.nan
    rows = on(hours, "2025-07-16")
    before = build_features(hours)[rows]
    after = build_features(scramble_after_cutoff(hours, "2025-07-16"))[rows]
    pd.testing.assert_frame_equal(before, after)


def test_lags_follow_the_clock(hours):
    features = build_features(hours)
    row = features[on(hours, "2025-07-16") & (hours["local_hour"] == 19)].iloc[0]
    for name, day in {
        "demand_2d": "2025-07-14",
        "demand_7d": "2025-07-09",
        "demand_9d": "2025-07-07",
        "demand_14d": "2025-07-02",
    }.items():
        same_hour = on(hours, day) & (hours["local_hour"] == 19)
        assert row[name] == hours.loc[same_hour, "demand_mw"].item()


def test_clock_change_days(hours):
    demand = by_day_and_hour(hours, "demand_mw")
    assert demand.shape[1] == 24

    # Spring: 02:00 does not exist and takes the value of 01:00.
    assert on(hours, "2025-03-30").sum() == 23
    spring = demand.loc["2025-03-30"]
    assert spring[2] == spring[1]

    # Autumn: 02:00 happens twice and is averaged. Both hours get a complete row.
    assert on(hours, "2025-10-26").sum() == 25
    repeated = on(hours, "2025-10-26") & (hours["local_hour"] == 2)
    assert demand.loc["2025-10-26", 2] == pytest.approx(hours.loc[repeated, "demand_mw"].mean())
    assert build_features(hours)[repeated].notna().all(axis=None)

    # The real source only publishes the second one.
    first, second = np.flatnonzero(repeated)
    hours.loc[first, "demand_mw"] = np.nan
    published = hours.loc[second, "demand_mw"]
    assert by_day_and_hour(hours, "demand_mw").loc["2025-10-26", 2] == published


def test_a_long_gap_leaves_the_features_empty(hours):
    gap = on(hours, "2025-07-14") & hours["local_hour"].isin([10, 11])
    hours.loc[gap, "demand_mw"] = np.nan
    features = build_features(hours)[on(hours, "2025-07-16")]
    assert features["day_demand_2d"].isna().all()
    with pytest.raises(DataError, match="day_demand_2d"):
        require_complete(features)


def test_calendar(hours):
    features = build_features(hours)
    first_of_may = features[on(hours, "2025-05-01")].iloc[0]  # a Thursday
    assert first_of_may[["holiday", "thursday"]].tolist() == [1, 1]
    assert features[on(hours, "2025-05-02")].iloc[0]["holiday_1d"] == 1
    assert features[on(hours, "2025-05-08")].iloc[0]["holiday_7d"] == 1
    assert features[on(hours, "2025-12-25")].iloc[0]["christmas"] == 1
