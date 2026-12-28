from datetime import UTC, date, datetime, timedelta

import pytest

from elec_fr import eco2mix
from elec_fr.api import DataError

LATER = datetime(2027, 1, 1, tzinfo=UTC)
REAL_TIME, CONSOLIDATED, FINAL = eco2mix.NATURES


def record(time, demand=50000, nature=FINAL, heure=None):
    numbers = dict.fromkeys(eco2mix.NUMBERS, 1)
    return {
        **numbers,
        "date_heure": time.isoformat(),
        "heure": heure or f"{time:%H:%M}",
        "nature": nature,
        "consommation": demand,
    }


def records(start, end, **kwargs):
    count = (end - start) // eco2mix.STEP
    return [record(start + i * eco2mix.STEP, **kwargs) for i in range(count)]


def utc(*args):
    return datetime(*args, tzinfo=UTC)


@pytest.fixture
def api(monkeypatch):
    """Rows returned by each dataset, and the queries received."""
    state = {"eco2mix-national-tr": [], "eco2mix-national-cons-def": [], "queries": []}

    def fake_get_json(url, params):
        state["queries"].append(params["where"])
        return state[url.split("/")[-3]]

    monkeypatch.setattr(eco2mix, "get_json", fake_get_json)
    return state


def test_month_is_queried_in_utc_and_complete(api):
    api["eco2mix-national-cons-def"] = records(utc(2024, 12, 1), utc(2025, 1, 1))
    table = eco2mix.fetch_month(date(2024, 12, 1), LATER)
    assert table.num_rows == 31 * 96
    assert table.schema == eco2mix.SCHEMA
    assert api["queries"][0] == (
        "date_heure>='2024-12-01T00:00:00Z' and date_heure<'2025-01-01T00:00:00Z'"
    )


def test_result_does_not_depend_on_the_order_of_the_response(api):
    rows = records(utc(2024, 2, 1), utc(2024, 3, 1))
    api["eco2mix-national-cons-def"] = rows
    first = eco2mix.fetch_month(date(2024, 2, 1), LATER)
    api["eco2mix-national-cons-def"] = rows[::-1]
    assert eco2mix.fetch_month(date(2024, 2, 1), LATER).equals(first)


def test_empty_response_fails(api):
    with pytest.raises(DataError, match="no rows"):
        eco2mix.fetch_month(date(2024, 1, 1), LATER)


def test_partial_response_fails(api):
    rows = records(utc(2024, 1, 1), utc(2024, 2, 1))
    api["eco2mix-national-cons-def"] = rows[:-1]
    with pytest.raises(DataError, match="1 rows missing"):
        eco2mix.fetch_month(date(2024, 1, 1), LATER)


def test_missing_demand_fails_beyond_the_tolerance(api):
    rows = records(utc(2024, 1, 1), utc(2024, 2, 1))
    for row in rows[:20]:
        row["consommation"] = None
    api["eco2mix-national-cons-def"] = rows
    assert eco2mix.fetch_month(date(2024, 1, 1), LATER).num_rows == len(rows)
    for row in rows[:400]:
        row["consommation"] = None
    with pytest.raises(DataError, match="demand missing"):
        eco2mix.fetch_month(date(2024, 1, 1), LATER)


def test_current_month_may_stop_after_the_publication_delay(api):
    now = utc(2026, 12, 3, 12)
    api["eco2mix-national-tr"] = records(utc(2026, 12, 1), now - timedelta(hours=6))
    assert eco2mix.fetch_month(date(2026, 12, 1), now).num_rows == 2 * 96 + 24
    api["eco2mix-national-tr"].pop()
    with pytest.raises(DataError, match="missing"):
        eco2mix.fetch_month(date(2026, 12, 1), now)


@pytest.mark.parametrize("reverse", [False, True])
def test_most_reliable_version_wins(reverse):
    time = utc(2026, 10, 31, 23)
    versions = [record(time, i, nature) for i, nature in enumerate(eco2mix.NATURES)]
    versions = versions[::-1] if reverse else versions
    (row,) = eco2mix.merge(versions)
    assert (row["nature"], row["consommation"]) == (FINAL, 2)
    (row,) = eco2mix.merge([v for v in versions if v["nature"] != FINAL])
    assert (row["nature"], row["consommation"]) == (CONSOLIDATED, 1)


def test_unknown_nature_fails():
    with pytest.raises(ValueError):
        eco2mix.merge([record(utc(2024, 1, 1), nature="Autre")])


def test_spring_clock_change_keeps_the_real_hour():
    time = utc(2024, 3, 31, 1)
    rows = [record(time, 3, heure="03:00"), record(time, 2, heure="02:00")]
    assert [row["consommation"] for row in eco2mix.merge(rows)] == [3]


def test_autumn_clock_change_gap_is_accepted(api):
    rows = records(utc(2024, 10, 1), utc(2024, 11, 1))
    lost = ("2024-10-27T00:00", "2024-10-27T00:15", "2024-10-27T00:30", "2024-10-27T00:45")
    api["eco2mix-national-cons-def"] = [r for r in rows if not r["date_heure"].startswith(lost)]
    assert eco2mix.fetch_month(date(2024, 10, 1), LATER).num_rows == 31 * 96 - 4


def test_numbers_sent_as_strings():
    assert [eco2mix.to_int(v) for v in (None, 0, "1910", -12, 5.0)] == [None, 0, 1910, -12, 5]


@pytest.mark.parametrize("value", ["ND", "", "1.5"])
def test_invalid_numbers_fail(value):
    with pytest.raises((DataError, ValueError)):
        eco2mix.to_int(value)
