"""The daily forecast: right hours, same result as the backtest, and no forecast on bad data."""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from conftest import on

from elec_fr.api import DataError
from elec_fr.backtest import backtest
from elec_fr.forecast import forecast_tomorrow

NOW = datetime(2026, 2, 3, 15, 17, tzinfo=UTC)  # 16:17 in Paris, forecast for 4 February


def as_seen_live(hours, today="2026-02-03", hour=15):
    """Rows up to tomorrow, with no demand after `hour` today."""
    dates = pd.DatetimeIndex(hours["local_date"])
    today = pd.Timestamp(today)
    hours = hours[dates <= today + pd.Timedelta(days=1)].copy()
    dates = pd.DatetimeIndex(hours["local_date"])
    unknown = (dates > today) | ((dates == today) & (hours["local_hour"] >= hour))
    hours.loc[unknown, "demand_mw"] = np.nan
    return hours


def test_live_and_backtest_give_the_same_forecast(hours):
    live = forecast_tomorrow(as_seen_live(hours), NOW)
    replay = backtest(hours, "2026-02-04", "2026-02-04")
    assert len(live) == 24
    assert list(live["hour_utc"]) == list(replay["hour_utc"])
    assert np.allclose(live["forecast_mw"], replay["forecast_mw"], atol=0.51)  # rounded to 1 MW
    assert (live["cutoff_utc"] == pd.Timestamp("2026-02-02T23:00Z")).all()
    assert (live["made_at_utc"] == pd.Timestamp(NOW)).all()


def test_any_run_of_the_same_day_gives_the_same_forecast(hours):
    early = forecast_tomorrow(as_seen_live(hours, hour=1), datetime(2026, 2, 3, 0, 30, tzinfo=UTC))
    late = forecast_tomorrow(as_seen_live(hours, hour=23), datetime(2026, 2, 3, 22, tzinfo=UTC))
    assert early["forecast_mw"].equals(late["forecast_mw"])


@pytest.mark.parametrize(
    ("today", "expected"), [("2026-03-28", 23), ("2025-10-25", 25), ("2026-03-29", 24)]
)
def test_clock_change_days_have_every_hour(hours, today, expected):
    noon = datetime.fromisoformat(f"{today}T12:00+00:00")
    assert len(forecast_tomorrow(as_seen_live(hours, today), noon)) == expected


def test_rte_forecast_may_be_missing(hours):
    seen = as_seen_live(hours)
    seen.loc[on(seen, "2026-02-04"), "rte_forecast_mw"] = np.nan
    assert forecast_tomorrow(seen, NOW)["rte_forecast_mw"].isna().all()


@pytest.mark.parametrize(
    ("day", "local_hours", "column", "message"),
    [
        ("2026-02-02", [23], "demand_mw", "No demand yet"),
        ("2026-02-02", [10, 11], "demand_mw", "day_demand_2d"),
        ("2026-01-28", [10, 11], "demand_mw", "demand_7d"),
        ("2026-02-04", range(24), "temperature_forecast_c", "temperature"),
    ],
)
def test_a_missing_input_stops_the_forecast(hours, day, local_hours, column, message):
    seen = as_seen_live(hours)
    seen.loc[on(seen, day) & seen["local_hour"].isin(local_hours), column] = np.nan
    with pytest.raises(DataError, match=message):
        forecast_tomorrow(seen, NOW)


def test_other_bad_tables_stop_the_forecast(hours):
    seen = as_seen_live(hours)
    with pytest.raises(DataError, match="23 hours instead of 24"):
        forecast_tomorrow(seen.iloc[:-1], NOW)
    with pytest.raises(DataError, match="0 hours instead of 24"):  # tables not updated today
        forecast_tomorrow(seen[~on(seen, "2026-02-04")], NOW)
    with pytest.raises(DataError, match="complete days to train on"):
        forecast_tomorrow(seen.iloc[-24 * 100 :], NOW)
    seen["demand_mw"] *= 10
    with pytest.raises(DataError, match="out of range"):
        forecast_tomorrow(seen, NOW)
