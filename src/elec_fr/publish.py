"""Files read by the dashboard, in <root>/dashboard. Their layout is in the archive's README.

Git keeps every version of a file, so history is split by month and a month is written only
when it changes. Live forecasts are only ever added at the end of a small text file.
"""

import json
import logging
import os
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa

from elec_fr import archive

log = logging.getLogger(__name__)

DEMAND_COLUMNS = [
    "hour_utc",
    "local_time",
    "data_status",
    "demand_mw",
    "baseline_mw",
    "rte_forecast_mw",
    "temperature_forecast_c",
]
BACKTEST_COLUMNS = [
    "hour_utc",
    "local_time",
    "data_status",
    "demand_mw",
    "forecast_mw",
    "baseline_mw",
    "rte_forecast_mw",
    "rte_corrected_mw",
]


def store_forecast(root: Path, forecast: pd.DataFrame) -> bool:
    """Add a day of forecasts to its month. Return False if that day was already stored.

    The first forecast of a day is the one that counts: a later run changes nothing.
    """
    day = f"{forecast['local_time'].iloc[0]:%Y-%m-%d}"
    file = root / "dashboard" / "forecast" / f"{day[:7]}.csv"
    old = file.read_bytes() if file.exists() else b""
    if old and day in set(pd.read_csv(file)["local_time"].str[:10]):
        log.info("%s: forecast already stored, first version kept", day)
        return False
    text = forecast.to_csv(
        index=False, header=not old, date_format="%Y-%m-%dT%H:%M:%S", lineterminator="\n"
    )
    _replace(file, old + text.encode())
    log.info("%s: forecast stored, %s hours", day, len(forecast))
    return True


def write_history(root: Path, hours: pd.DataFrame, generation: pd.DataFrame) -> None:
    """Write demand and generation by month, only the months that changed."""
    _write_months(root, "dashboard/demand", hours[DEMAND_COLUMNS], hours["hour_utc"])
    _write_months(
        root, "dashboard/generation", generation, pd.to_datetime(generation["local_date"])
    )


def write_backtest(root: Path, year: int, result: pd.DataFrame, scores: pd.DataFrame) -> None:
    """Write a year of backtest forecasts and their scores."""
    table = pa.Table.from_pandas(_rounded(result[BACKTEST_COLUMNS]), preserve_index=False)
    table = table.replace_schema_metadata()
    archive.write_file(root / "dashboard" / "backtest" / f"{year}.parquet", table)
    text = scores.round(2).to_csv(index=False, lineterminator="\n")
    _replace(root / "dashboard" / "backtest" / f"{year}-scores.csv", text.encode())


def write_status(root: Path, hours: pd.DataFrame, now: datetime) -> None:
    """Say when the files were updated and how recent the demand is. Written last."""
    status = {
        "updated_at_utc": f"{now:%Y-%m-%dT%H:%M:%SZ}",
        "last_demand_hour_utc": (
            f"{hours.loc[hours['demand_mw'].notna(), 'hour_utc'].max():%Y-%m-%dT%H:%M:%SZ}"
        ),
    }
    _replace(root / "dashboard" / "status.json", (json.dumps(status, indent=2) + "\n").encode())


def _write_months(root: Path, folder: str, rows: pd.DataFrame, times: pd.Series) -> None:
    rows = _rounded(rows)
    for (year, month), part in rows.groupby([times.dt.year, times.dt.month]):
        table = pa.Table.from_pandas(part, preserve_index=False).replace_schema_metadata()
        day = date(year, month, 1)
        old = archive.read(root, folder, day)
        if old is None or not old.equals(table):
            archive.write(root, folder, day, table)
            log.info("%s %s: %s rows", folder, f"{day:%Y-%m}", table.num_rows)


def _rounded(rows: pd.DataFrame) -> pd.DataFrame:
    # Averages computed again differ by tiny amounts. Removing this noise first keeps a value
    # halfway between two roundings, such as 69,759.75, on the same side every time.
    numbers = rows.select_dtypes("float").columns
    return rows.round(dict.fromkeys(numbers, 6)).round(dict.fromkeys(numbers, 1))


def _replace(file: Path, content: bytes) -> None:
    """Write a file in one step: a crash leaves the old version or the new one."""
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_suffix(".tmp")
    temporary.write_bytes(content)
    os.replace(temporary, file)
