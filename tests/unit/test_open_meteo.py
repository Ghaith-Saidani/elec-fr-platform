from datetime import UTC, date, datetime, timedelta

import pytest

from elec_fr import open_meteo
from elec_fr.api import DataError

LATER = datetime(2027, 1, 1, tzinfo=UTC)


@pytest.fixture
def api(monkeypatch):
    """Fake API that answers the requested days. Change `edit` to damage the answer."""
    state = {"edit": lambda locations: None}

    def fake_get_json(url, params):
        state["params"] = params
        start = datetime.fromisoformat(params["start_date"])
        hours = ((datetime.fromisoformat(params["end_date"]) - start).days + 1) * 24
        locations = [
            {
                "hourly": {
                    "time": [f"{start + timedelta(hours=h):%Y-%m-%dT%H:%M}" for h in range(hours)],
                    open_meteo.FORECAST: [float(city)] * hours,
                    open_meteo.LATEST: [20.0] * hours,
                }
            }
            for city in range(len(open_meteo.CITIES))
        ]
        state["edit"](locations)
        return locations

    monkeypatch.setattr(open_meteo, "get_json", fake_get_json)
    return state


def test_full_month_for_every_city(api):
    table = open_meteo.fetch_month(date(2024, 2, 1), LATER)
    assert table.num_rows == 29 * 24 * 8
    assert (api["params"]["start_date"], api["params"]["end_date"]) == ("2024-02-01", "2024-02-29")
    last = table.to_pylist()[-1]
    assert last["city"] == "Marseille"
    assert last["temperature_2m_previous_day2"] == 7.0
    assert last["temperature_2m_not_for_training"] == 20.0


def test_current_month_stops_tomorrow(api):
    open_meteo.fetch_month(date(2026, 12, 1), datetime(2026, 12, 29, 6, tzinfo=UTC))
    assert api["params"]["end_date"] == "2026-12-30"


def test_tomorrow_can_be_in_the_next_month(api):
    now = datetime(2026, 12, 31, 6, tzinfo=UTC)
    assert open_meteo.fetch_month(date(2026, 12, 1), now).num_rows == 31 * 24 * 8
    assert open_meteo.fetch_month(date(2027, 1, 1), now).num_rows == 24 * 8


def test_tomorrow_follows_the_date_in_paris(api):
    # 00:37 on 31 December in Paris, still 30 December in UTC.
    now = datetime(2026, 12, 30, 23, 37, tzinfo=UTC)
    assert open_meteo.fetch_month(date(2027, 1, 1), now).num_rows == 24 * 8


def blank(column, hour):
    def edit(locations):
        locations[3]["hourly"][column][hour] = None

    return edit


@pytest.mark.parametrize(
    "edit",
    [
        lambda locations: locations.pop(),
        lambda locations: locations[0]["hourly"]["time"].pop(),
        lambda locations: locations[0]["hourly"][open_meteo.FORECAST].pop(),
        blank(open_meteo.FORECAST, 5),
        blank(open_meteo.LATEST, 5),
    ],
)
def test_partial_response_fails(api, edit):
    api["edit"] = edit
    with pytest.raises((DataError, ValueError)):
        open_meteo.fetch_month(date(2024, 2, 1), LATER)


def test_forecast_may_be_missing_only_before_the_api_archive_starts(api):
    api["edit"] = blank(open_meteo.FORECAST, 19 * 24 + 11)
    assert open_meteo.fetch_month(date(2024, 1, 1), LATER)["temperature_2m_previous_day2"][0]
    api["edit"] = blank(open_meteo.FORECAST, 19 * 24 + 12)
    with pytest.raises(DataError):
        open_meteo.fetch_month(date(2024, 1, 1), LATER)
