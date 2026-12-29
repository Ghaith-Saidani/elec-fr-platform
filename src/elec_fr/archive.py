"""Permanent Parquet archive: <root>/<source>/<YYYY-MM>.parquet."""

import os
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq


def path(root: Path, source: str, month: date) -> Path:
    return root / source / f"{month:%Y-%m}.parquet"


def months(root: Path, source: str) -> list[date]:
    """Archived months, oldest first."""
    files = sorted((root / source).glob("*.parquet"))
    return [date.fromisoformat(f"{file.stem}-01") for file in files]


def read(root: Path, source: str, month: date) -> pa.Table | None:
    file = path(root, source, month)
    return pq.read_table(file) if file.exists() else None


def write(root: Path, source: str, month: date, table: pa.Table) -> None:
    write_file(path(root, source, month), table)


def write_file(file: Path, table: pa.Table) -> None:
    """Replace a file in one step: a crash leaves the old file or the new one, never half."""
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_suffix(".tmp")
    pq.write_table(table, temporary, compression="zstd")
    os.replace(temporary, file)
