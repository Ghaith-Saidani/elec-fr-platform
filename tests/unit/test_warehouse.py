from datetime import date
from unittest.mock import create_autospec

import pytest
from google.cloud import bigquery

from elec_fr.warehouse import load_month, month_key

SCHEMA = [bigquery.SchemaField("value", "INT64")]


@pytest.fixture
def client():
    return create_autospec(bigquery.Client, instance=True)


@pytest.mark.parametrize(
    ("day", "expected"), [(date(2024, 1, 31), 202401), (date(2026, 12, 1), 202612)]
)
def test_month_key(day, expected):
    assert month_key(day) == expected


def test_load_replaces_only_the_requested_month(client):
    load_month(client, "p.d.t", 202401, [{"value": 1}], SCHEMA)

    (rows, destination), kwargs = client.load_table_from_json.call_args
    assert destination == "p.d.t$202401"
    assert rows == [{"value": 1, "month_key": 202401}]
    assert kwargs["job_config"].write_disposition == "WRITE_TRUNCATE"


def test_load_waits_for_the_job(client):
    load_month(client, "p.d.t", 202401, [{"value": 1}], SCHEMA)
    client.load_table_from_json.return_value.result.assert_called_once_with()


def test_empty_response_never_wipes_a_month(client):
    with pytest.raises(ValueError, match="no rows"):
        load_month(client, "p.d.t", 202401, [], SCHEMA)
    client.load_table_from_json.assert_not_called()


@pytest.mark.parametrize("month", [202400, 202413])
def test_invalid_month_is_rejected(client, month):
    with pytest.raises(ValueError, match="Invalid month"):
        load_month(client, "p.d.t", month, [{"value": 1}], SCHEMA)
