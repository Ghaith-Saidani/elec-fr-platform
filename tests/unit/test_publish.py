"""Published files: forecasts are never rewritten, and unchanged months are not touched."""

import json
from datetime import UTC, date, datetime

import pandas as pd
import pytest
from conftest import on

from elec_fr import archive, publish


def day_of_forecasts(day, value=50_000):
    utc = pd.date_range(pd.Timestamp(day, tz="Europe/Paris"), periods=24, freq="h").tz_convert(
        "UTC"
    )
    return pd.DataFrame(
        {
            "hour_utc": utc,
            "local_time": utc.tz_convert("Europe/Paris").tz_localize(None),
            "forecast_mw": value,
            "rte_forecast_mw": pd.array([None] * 24, dtype="Int64"),
            "made_at_utc": pd.Timestamp("2026-12-29T15:17Z"),
        }
    )


def test_stored_forecasts_are_never_rewritten(tmp_path):
    file = tmp_path / "dashboard" / "forecast" / "2026-12.csv"
    assert publish.store_forecast(tmp_path, day_of_forecasts("2026-12-30"))
    first = file.read_bytes()

    # Same day again, with another result: nothing changes.
    assert not publish.store_forecast(tmp_path, day_of_forecasts("2026-12-30", 60_000))
    assert file.read_bytes() == first

    # The next day is added after the first one, and the next month has its own file.
    assert publish.store_forecast(tmp_path, day_of_forecasts("2026-12-31"))
    assert file.read_bytes().startswith(first)
    assert publish.store_forecast(tmp_path, day_of_forecasts("2027-01-01"))
    stored = pd.read_csv(file, parse_dates=["hour_utc"])
    assert len(stored) == 48
    assert stored["local_time"].iloc[0] == "2026-12-30T00:00:00"
    assert stored["hour_utc"].iloc[0] == pd.Timestamp("2026-12-29T23:00:00")
    assert stored["rte_forecast_mw"].isna().all()
    assert (file.parent / "2027-01.csv").exists()


@pytest.fixture
def generation():
    days = [date(2025, 7, 31), date(2025, 8, 1)]
    return pd.DataFrame({"local_date": days, "nuclear_mw": [40_000.0, 41_000.0]})


def test_only_changed_months_are_written(tmp_path, hours, generation, monkeypatch):
    dates = pd.DatetimeIndex(hours["local_date"])
    hours = hours[(dates >= "2025-07-05") & (dates <= "2025-08-20")].copy()
    generation["nuclear_mw"] = [69_759.75 + 1e-9, 1_011.75 - 1e-9]  # halfway between two roundings
    publish.write_history(tmp_path, hours, generation)
    assert archive.months(tmp_path, "dashboard/demand") == [date(2025, 7, 1), date(2025, 8, 1)]

    written = []
    write = archive.write
    monkeypatch.setattr(archive, "write", lambda *args: (written.append(args[1:3]), write(*args)))
    hours["demand_mw"] += 1e-9  # noise of an average computed again
    generation["nuclear_mw"] = [69_759.75 - 1e-9, 1_011.75 + 1e-9]
    publish.write_history(tmp_path, hours, generation)
    assert written == []

    hours.loc[on(hours, "2025-08-10"), "demand_mw"] += 100
    publish.write_history(tmp_path, hours, generation)
    assert written == [("dashboard/demand", date(2025, 8, 1))]


def test_status_gives_the_age_of_the_data(tmp_path, hours):
    hours.loc[on(hours, "2026-04-10"), "demand_mw"] = float("nan")
    publish.write_status(tmp_path, hours, datetime(2026, 4, 10, 14, 17, tzinfo=UTC))
    status = json.loads((tmp_path / "dashboard" / "status.json").read_text())
    assert status == {
        "updated_at_utc": "2026-04-10T14:17:00Z",
        "last_demand_hour_utc": "2026-04-09T21:00:00Z",
    }
