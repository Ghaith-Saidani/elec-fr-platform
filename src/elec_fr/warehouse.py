"""Idempotent monthly loads into BigQuery, without DML.

The BigQuery sandbox rejects MERGE and DELETE, and expires date partitions
older than 60 days. So each month is an integer partition (YYYYMM) that a load
job replaces as a whole: running the same month twice gives the same table.
"""

import logging
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from typing import Any

import pyarrow as pa
from google.cloud import bigquery

log = logging.getLogger(__name__)

PARTITION_COLUMN = "month_key"
BIGQUERY_TYPES = {pa.string(): "STRING", pa.int64(): "INT64", pa.float64(): "FLOAT64"}


def month_key(day: date) -> int:
    """Return the YYYYMM partition key of a date."""
    return day.year * 100 + day.month


def load_month(
    client: bigquery.Client,
    table_id: str,
    month: int,
    rows: Iterable[dict[str, Any]],
    schema: Sequence[bigquery.SchemaField],
) -> bigquery.LoadJob:
    """Replace one month of a table and wait for the load to finish."""
    if not 1 <= month % 100 <= 12:
        raise ValueError(f"Invalid month key: {month}")
    records = [{**row, PARTITION_COLUMN: month} for row in rows]
    if not records:
        raise ValueError(f"Refusing to replace month {month} with no rows")

    config = bigquery.LoadJobConfig(
        schema=[*schema, bigquery.SchemaField(PARTITION_COLUMN, "INT64", mode="REQUIRED")],
        range_partitioning=bigquery.RangePartitioning(
            field=PARTITION_COLUMN,
            range_=bigquery.PartitionRange(start=201201, end=203101, interval=1),
        ),
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    job = client.load_table_from_json(records, f"{table_id}${month}", job_config=config)
    job.result()
    return job


def load_table(client: bigquery.Client, table_id: str, month: date, table: pa.Table) -> None:
    """Replace one month with the content of an Arrow table."""
    schema = [
        bigquery.SchemaField(
            field.name,
            "TIMESTAMP" if pa.types.is_timestamp(field.type) else BIGQUERY_TYPES[field.type],
            mode="NULLABLE" if field.nullable else "REQUIRED",
        )
        for field in table.schema
    ]
    rows = [
        {k: v.isoformat() if isinstance(v, datetime) else v for k, v in row.items()}
        for row in table.to_pylist()
    ]
    job = load_month(client, table_id, month_key(month), rows, schema)
    log.info("%s %s: %s rows, %s bytes", table_id, month, job.output_rows, job.output_bytes)
