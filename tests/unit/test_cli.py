"""Archive, daily refresh and loading, with fake sources and a fake warehouse."""

from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import Mock, create_autospec

import pyarrow as pa
import pytest
from google.cloud import bigquery

from elec_fr import __main__ as cli
from elec_fr import archive, eco2mix
from elec_fr.api import DataError
from elec_fr.warehouse import load_table

NOW = datetime(2026, 12, 29, 6, tzinfo=UTC)
JANUARY, FEBRUARY = date(2024, 1, 1), date(2024, 2, 1)


def table(demand=1, nature=eco2mix.FINAL):
    row = {"date_heure": datetime(2024, 1, 1, tzinfo=UTC), "nature": nature}
    return pa.Table.from_pylist([{**row, "consommation": demand}], schema=eco2mix.SCHEMA)


@pytest.fixture
def fetch(monkeypatch):
    fetch = Mock(return_value=table())
    monkeypatch.setitem(cli.SOURCES, "eco2mix", SimpleNamespace(fetch_month=fetch))
    return fetch


def test_archive_round_trip_and_identical_bytes(tmp_path):
    archive.write(tmp_path, "eco2mix", JANUARY, table())
    first = archive.path(tmp_path, "eco2mix", JANUARY).read_bytes()
    archive.write(tmp_path, "eco2mix", JANUARY, table())
    assert archive.path(tmp_path, "eco2mix", JANUARY).read_bytes() == first
    assert archive.read(tmp_path, "eco2mix", JANUARY).equals(table())
    assert [p.name for p in tmp_path.rglob("*.*")] == ["2024-01.parquet"]


def test_interrupted_write_keeps_the_old_file(tmp_path, monkeypatch):
    archive.write(tmp_path, "eco2mix", JANUARY, table(1))
    monkeypatch.setattr(archive.os, "replace", Mock(side_effect=OSError))
    with pytest.raises(OSError):
        archive.write(tmp_path, "eco2mix", JANUARY, table(2))
    assert archive.read(tmp_path, "eco2mix", JANUARY).equals(table(1))
    assert archive.months(tmp_path, "eco2mix") == [JANUARY]


def test_same_month_twice_is_stored_and_loaded_once(tmp_path, fetch):
    warehouse = Mock()
    targets = [("eco2mix", JANUARY)]
    assert cli.refresh(tmp_path, targets, NOW, warehouse)
    assert cli.refresh(tmp_path, targets, NOW, warehouse)
    assert warehouse.load.call_count == 1

    fetch.return_value = table(2)
    assert cli.refresh(tmp_path, targets, NOW, warehouse)
    assert warehouse.load.call_count == 2
    assert archive.read(tmp_path, "eco2mix", JANUARY).equals(table(2))


def test_bad_download_keeps_good_data_and_other_months_continue(tmp_path, fetch):
    archive.write(tmp_path, "eco2mix", JANUARY, table(1))
    fetch.side_effect = [DataError("no rows"), table(2)]
    assert not cli.refresh(tmp_path, [("eco2mix", JANUARY), ("eco2mix", FEBRUARY)], NOW)
    assert archive.read(tmp_path, "eco2mix", JANUARY).equals(table(1))
    assert archive.read(tmp_path, "eco2mix", FEBRUARY).equals(table(2))


def test_failed_load_is_retried_on_the_next_run(tmp_path, fetch):
    warehouse = Mock()
    warehouse.load.side_effect = [RuntimeError, None]
    assert not cli.refresh(tmp_path, [("eco2mix", JANUARY)], NOW, warehouse)
    assert cli.refresh(tmp_path, [("eco2mix", JANUARY)], NOW, warehouse)
    assert warehouse.load.call_count == 2


def test_daily_covers_recent_and_not_final_months(tmp_path):
    archive.write(tmp_path, "eco2mix", JANUARY, table())
    archive.write(tmp_path, "eco2mix", FEBRUARY, table(nature="Données consolidées"))
    archive.write(tmp_path, "eco2mix", date(2026, 12, 1), table())
    now = datetime(2026, 12, 31, 6, tzinfo=UTC)
    assert cli.months_to_refresh(tmp_path, now) == [
        ("eco2mix", FEBRUARY),
        ("eco2mix", date(2026, 12, 1)),
        ("open_meteo", date(2026, 12, 1)),
        ("open_meteo", date(2027, 1, 1)),
    ]


def test_daily_downloads_the_weather_of_tomorrow_just_after_midnight_in_paris(tmp_path):
    for source in cli.SOURCES:
        archive.write(tmp_path, source, date(2026, 12, 1), table())
    now = datetime(2026, 12, 30, 23, 37, tzinfo=UTC)  # 00:37 on 31 December in Paris
    assert ("open_meteo", date(2027, 1, 1)) in cli.months_to_refresh(tmp_path, now)


def test_daily_fills_the_gap_after_a_long_outage(tmp_path):
    for source in cli.SOURCES:
        archive.write(tmp_path, source, date(2026, 9, 1), table())
    now = datetime(2026, 12, 29, 6, tzinfo=UTC)
    months = [date(2026, month, 1) for month in (9, 10, 11, 12)]
    assert cli.months_to_refresh(tmp_path, now) == [(s, m) for s in cli.SOURCES for m in months]


def test_load_selects_months_and_rebuild_takes_everything(tmp_path):
    for source in cli.SOURCES:
        for month in (JANUARY, FEBRUARY):
            archive.write(tmp_path, source, month, table())
    warehouse = Mock()
    cli.load(tmp_path, FEBRUARY, FEBRUARY, warehouse)
    assert [c.args[:2] for c in warehouse.load.call_args_list] == [
        ("eco2mix", FEBRUARY),
        ("open_meteo", FEBRUARY),
    ]
    warehouse.drop.assert_not_called()

    warehouse.reset_mock()
    cli.load(tmp_path, FEBRUARY, FEBRUARY, warehouse, rebuild=True)
    assert warehouse.drop.call_count == 2
    assert warehouse.load.call_count == 4


def test_rebuild_without_archive_never_drops_a_table(tmp_path):
    archive.write(tmp_path, "eco2mix", JANUARY, table())  # open_meteo is missing
    warehouse = Mock()
    with pytest.raises(SystemExit):
        cli.load(tmp_path, JANUARY, JANUARY, warehouse, rebuild=True)
    warehouse.drop.assert_not_called()


def test_load_table_converts_types():
    client = create_autospec(bigquery.Client, instance=True)
    load_table(client, "p.raw.eco2mix", JANUARY, table())
    (rows, destination), kwargs = client.load_table_from_json.call_args
    assert destination == "p.raw.eco2mix$202401"
    assert rows[0]["date_heure"] == "2024-01-01T00:00:00+00:00"
    fields = {f.name: (f.field_type, f.mode) for f in kwargs["job_config"].schema}
    assert fields["date_heure"] == ("TIMESTAMP", "REQUIRED")
    assert fields["consommation"] in {("INT64", "NULLABLE"), ("INTEGER", "NULLABLE")}
    assert fields["month_key"][1] == "REQUIRED"


@pytest.mark.parametrize(
    ("expiry", "months", "expected"),
    [
        (datetime(2027, 2, 26, tzinfo=UTC), {"202401"}, False),
        (datetime(2027, 1, 5, tzinfo=UTC), {"202401"}, True),  # expires within 15 days
        (None, set(), True),  # table already gone
        (datetime(2027, 2, 26, tzinfo=UTC), {"202402"}, True),  # an earlier rebuild was cut short
    ],
)
def test_raw_is_renewed_only_when_needed(tmp_path, monkeypatch, expiry, months, expected):
    monkeypatch.setattr(cli, "SOURCES", {"eco2mix": None})
    archive.write(tmp_path, "eco2mix", JANUARY, table())
    warehouse = create_autospec(cli.Warehouse, instance=True)
    warehouse.expiry.return_value = expiry
    warehouse.months.return_value = months
    assert cli.needs_renewal(tmp_path, warehouse, NOW) is expected
