"""Prove the design assumptions against a real BigQuery sandbox.

Run with: GCP_PROJECT_ID=<project> pytest -m sandbox -n 4
Each test uses its own small table and removes it afterwards.
"""

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from google.api_core.exceptions import Forbidden
from google.cloud import bigquery

from elec_fr.warehouse import load_month

PROJECT = os.environ.get("GCP_PROJECT_ID")
SCHEMA = [bigquery.SchemaField("value", "INT64")]

pytestmark = [
    pytest.mark.sandbox,
    pytest.mark.skipif(not PROJECT, reason="GCP_PROJECT_ID is not set"),
]


@pytest.fixture(scope="module")
def client():
    return bigquery.Client(project=PROJECT, location="EU")


@pytest.fixture
def table_id(client):
    name = f"{PROJECT}.ci.assumption_{uuid.uuid4().hex[:12]}"
    yield name
    client.delete_table(name, not_found_ok=True)


def rows_by_month(client, table_id):
    query = f"SELECT month_key, SUM(value) AS total FROM `{table_id}` GROUP BY month_key"
    return {row.month_key: row.total for row in client.query_and_wait(query)}


def test_monthly_load_is_idempotent_and_keeps_old_months(client, table_id):
    load_month(client, table_id, 202401, [{"value": 1}, {"value": 2}], SCHEMA)
    load_month(client, table_id, 202402, [{"value": 10}], SCHEMA)
    load_month(client, table_id, 202401, [{"value": 1}, {"value": 2}], SCHEMA)
    assert rows_by_month(client, table_id) == {202401: 3, 202402: 10}


def test_old_date_partitions_are_lost(client, table_id):
    """Why we do not use the more common daily partitioning."""
    config = bigquery.LoadJobConfig(
        schema=[bigquery.SchemaField("day", "DATE")],
        time_partitioning=bigquery.TimePartitioning(field="day"),
    )
    client.load_table_from_json([{"day": "2024-01-01"}], table_id, job_config=config).result()
    rows = list(client.query_and_wait(f"SELECT COUNT(*) AS n FROM `{table_id}`"))
    assert rows[0].n == 0


def test_dml_is_rejected(client, table_id):
    """Also a safety check: it fails if billing is ever enabled."""
    load_month(client, table_id, 202401, [{"value": 1}], SCHEMA)
    with pytest.raises(Forbidden, match="(?i)billing"):
        client.query_and_wait(f"DELETE FROM `{table_id}` WHERE TRUE")


def test_tables_expire_within_60_days(client, table_id):
    load_month(client, table_id, 202401, [{"value": 1}], SCHEMA)
    expires = client.get_table(table_id).expires
    assert expires is not None
    assert expires <= datetime.now(UTC) + timedelta(days=60, minutes=5)
