"""Tables of the dashboard: calendar edges, missing files and scores."""

from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

pytest.importorskip("streamlit")

import feed
from publisher import Publisher


def load(publisher, today):
    return feed.load(today, fetch=publisher.fetch)


def test_months_cross_the_year():
    assert feed.months(date(2026, 11, 30), date(2027, 1, 1)) == ["2026-11", "2026-12", "2027-01"]


@pytest.mark.parametrize(
    ("day", "hours"),
    [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (date(2026, 12, 31), 24)],
)
def test_a_day_follows_the_paris_clock(day, hours):
    index = feed.day_hours(day, day)
    assert len(index) == hours
    assert set(feed.paris_day(pd.Series(index))) == {day}


@pytest.mark.parametrize(
    "target",
    [
        date(2026, 12, 30),
        date(2027, 1, 1),  # new month and new year
        date(2026, 3, 29),  # 23 hours
        date(2026, 10, 25),  # 25 hours
        date(2026, 10, 26),  # the day before has 25 hours
    ],
)
def test_next_forecast_follows_demand_of_the_day_before(target):
    today = target - timedelta(days=1)
    publisher = Publisher(today)
    found, table = feed.next_forecast(load(publisher, today))
    assert found == target
    days = feed.paris_day(table["hour_utc"])
    assert list(table["hour_utc"]) == list(feed.day_hours(today, target))
    assert table.loc[days == target, "forecast_mw"].notna().all()
    assert table.loc[days == today, "forecast_mw"].isna().all()
    assert table.loc[table["demand_mw"].notna(), "hour_utc"].max() == publisher.last_demand


def test_rte_forecast_may_be_empty_or_come_later():
    today = date(2026, 12, 29)
    publisher = Publisher(today)
    _, table = feed.next_forecast(load(publisher, today))
    assert table["rte_forecast_mw"].isna().all()

    publisher.rte_published = True  # in the demand file, after the forecast was made
    _, table = feed.next_forecast(load(publisher, today))
    assert table["rte_forecast_mw"].notna().sum() == 24


def test_live_results_need_a_measured_hour():
    today = date(2026, 12, 29)
    assert feed.live_results(load(Publisher(today), today)).empty

    results = feed.live_results(load(Publisher(today, live_days=4), today))
    # Two days are over, today is measured from 00:00 to 11:00, and tomorrow is not.
    assert len(results) == 2 * 24 + 12
    assert set(results.columns) == set(feed.BACKTEST)


def test_score_uses_the_same_hours_for_all():
    table = pd.DataFrame(
        {
            "hour_utc": pd.date_range("2026-01-01", periods=3, freq="h", tz="UTC"),
            "demand_mw": [100.0, 200.0, 100.0],
            "forecast_mw": [110.0, 180.0, 900.0],
            "baseline_mw": [100.0, 100.0, 100.0],
            "rte_forecast_mw": [90.0, 200.0, None],  # the last hour does not count
        }
    )
    scores = feed.score(table).set_index("forecast")
    assert (scores["hours"] == 2).all()
    assert scores["mae_mw"].to_dict() == {"model": 15, "rte": 5, "baseline": 50}
    assert scores.loc["model", "mape_pct"] == pytest.approx(10)


def test_a_missing_hour_leaves_an_empty_row():
    table = pd.DataFrame({"hour_utc": feed.day_hours(date(2026, 10, 25), date(2026, 10, 25))})
    table["demand_mw"] = 1.0
    week = feed.last_days(table.drop(index=2), date(2026, 10, 25), 7)
    assert len(week) == 7 * 24 + 1
    assert week["demand_mw"].notna().sum() == 24


def test_missing_files_are_not_failures():
    snapshot = feed.load(date(2026, 12, 29), fetch=lambda path: None)
    assert snapshot.failed == ()
    assert snapshot.status == {}
    assert feed.next_forecast(snapshot) is None
    assert feed.live_results(snapshot).empty
    assert feed.generation_mix(snapshot.generation).empty


def test_one_bad_file_does_not_hide_the_others():
    today = date(2026, 12, 29)
    publisher = Publisher(today)
    publisher.replaced["forecast/2026-12.csv"] = b"<html>Not a forecast</html>"
    publisher.down.add("generation/2026-12.parquet")
    snapshot = load(publisher, today)
    assert snapshot.failed == ("forecast/2026-12.csv", "generation/2026-12.parquet")
    assert snapshot.forecast.empty
    assert len(snapshot.demand)
    assert len(snapshot.generation)  # November is still there


def test_stale_after_a_missed_run():
    now = datetime(2026, 12, 30, 21, 0, tzinfo=UTC)
    fresh = {
        "updated_at_utc": pd.Timestamp("2026-12-29T15:30Z"),
        "last_demand_hour_utc": pd.Timestamp("2026-12-29T14:00Z"),
    }
    assert not feed.is_stale(fresh, now)
    assert feed.is_stale(fresh, now + timedelta(hours=7))
    # The pipeline runs, but the source has stopped sending demand.
    stuck = fresh | {"last_demand_hour_utc": pd.Timestamp("2026-12-28T20:00Z")}
    assert feed.is_stale(stuck, now)


def test_generation_shares():
    today = date(2026, 12, 29)
    mix = feed.generation_mix(load(Publisher(today), today).generation)
    last = mix.iloc[-1]
    assert len(mix) == 30
    assert last["local_date"] == today - timedelta(days=1)
    assert last["fossil"] == 3_000
    assert last["nuclear_share"] == pytest.approx(40 / 60)
    assert last["renewable_share"] == pytest.approx(17 / 60)
    assert last["net_exports_mw"] == 7_000
