"""Command line: python -m elec_fr {daily,backfill,load,renew,forecast,backtest,compare} --help"""

import argparse
import logging
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pyarrow as pa
from google.api_core.exceptions import NotFound
from google.cloud import bigquery

from elec_fr import archive, eco2mix, open_meteo, publish
from elec_fr.backtest import backtest, score_table
from elec_fr.forecast import forecast_tomorrow
from elec_fr.model import CANDIDATES
from elec_fr.months import month_range, tomorrow_in_paris
from elec_fr.warehouse import load_table

log = logging.getLogger("elec_fr")

# The name is both the archive folder and the BigQuery table in `raw`.
SOURCES = {"eco2mix": eco2mix, "open_meteo": open_meteo}
FIRST_MONTH = date(2024, 1, 1)
RECENT = timedelta(days=10)
RENEW_BEFORE = timedelta(days=15)  # leaves two weeks to fix a failing pipeline


class Warehouse:
    """The `raw` tables and the marts of the project named by GCP_PROJECT_ID."""

    def __init__(self) -> None:
        self.project = os.environ["GCP_PROJECT_ID"]
        self.client = bigquery.Client(project=self.project, location="EU")

    def table_id(self, source: str) -> str:
        return f"{self.project}.raw.{source}"

    def load(self, source: str, month: date, table: pa.Table) -> None:
        load_table(self.client, self.table_id(source), month, table)

    def drop(self, source: str) -> None:
        self.client.delete_table(self.table_id(source), not_found_ok=True)

    def expiry(self, source: str) -> datetime | None:
        """Return when the table expires, or None if it does not exist."""
        try:
            return self.client.get_table(self.table_id(source)).expires
        except NotFound:
            return None

    def read_mart(self, name: str) -> pd.DataFrame:
        """Return a whole table of `marts`, sorted by its first column (the hour or the day)."""
        rows = self.client.list_rows(f"{self.project}.marts.{name}")
        table = rows.to_arrow(create_bqstorage_client=False).to_pandas()
        return table.sort_values(table.columns[0], ignore_index=True)

    def months(self, source: str) -> set[str]:
        """Return the YYYYMM keys of the months in the table."""
        return set(self.client.list_partitions(self.table_id(source)))


def months_to_refresh(root: Path, now: datetime) -> list[tuple[str, date]]:
    """Months since the last run, plus every éco2mix month that RTE has not declared final."""

    def since_last_run(source: str, end: date) -> list[date]:
        # The last archived month matters after a long stop: it may be incomplete.
        return month_range(min([(now - RECENT).date(), *archive.months(root, source)[-1:]]), end)

    not_final = {
        month
        for month in archive.months(root, "eco2mix")
        if set(archive.read(root, "eco2mix", month)["nature"].to_pylist()) != {eco2mix.FINAL}
    }
    demand = sorted(not_final.union(since_last_run("eco2mix", now.date())))
    # Weather goes up to tomorrow, which may be in the next month.
    weather = since_last_run("open_meteo", tomorrow_in_paris(now))
    return [("eco2mix", month) for month in demand] + [("open_meteo", month) for month in weather]


def refresh(
    root: Path, targets: list[tuple[str, date]], now: datetime, warehouse: Warehouse | None = None
) -> bool:
    """Download months and store those that changed. Return False if any month failed.

    BigQuery is loaded before the archive is written: if the load fails, the
    month still counts as changed on the next run.
    """
    ok = True
    for source, month in targets:
        try:
            table = SOURCES[source].fetch_month(month, now)
            old = archive.read(root, source, month)
            if old is not None and old.equals(table):
                log.info("%s %s: unchanged", source, f"{month:%Y-%m}")
                continue
            if warehouse:
                warehouse.load(source, month, table)
            archive.write(root, source, month, table)
            log.info("%s %s: archived %s rows", source, f"{month:%Y-%m}", table.num_rows)
        except Exception:  # one bad month must not block the others
            log.exception("%s %s: failed, previous data kept", source, f"{month:%Y-%m}")
            ok = False
    return ok


def load(root: Path, start: date, end: date, warehouse: Warehouse, rebuild: bool = False) -> None:
    """Load archived months into BigQuery.

    A sandbox table expires 60 days after its creation, even if it is reloaded.
    `rebuild` deletes and recreates it from the whole archive to restart the clock.
    """
    # Read everything first, so that a broken archive cannot cost us the table.
    tables = {
        source: {
            month: archive.read(root, source, month)
            for month in archive.months(root, source)
            if rebuild or start <= month <= end
        }
        for source in SOURCES
    }
    for source, by_month in tables.items():
        if not by_month:
            raise SystemExit(f"No archived month to load for {source} in {root}")
    for source, by_month in tables.items():
        if rebuild:
            warehouse.drop(source)
        for month, table in by_month.items():
            warehouse.load(source, month, table)


def needs_renewal(root: Path, warehouse: Warehouse, now: datetime) -> bool:
    """Is a raw table missing, close to its expiry, or without some archived months?"""
    for source in SOURCES:
        expiry = warehouse.expiry(source)
        if expiry is None or expiry < now + RENEW_BEFORE:
            log.info("%s: missing or expiring (%s)", source, expiry)
            return True
        archived = {f"{month:%Y%m}" for month in archive.months(root, source)}
        if missing := archived - warehouse.months(source):
            log.info("%s: months missing in BigQuery: %s", source, sorted(missing))
            return True
        log.info("%s: complete, expires on %s", source, f"{expiry:%Y-%m-%d}")
    return False


def forecast(root: Path, warehouse: Warehouse, now: datetime) -> None:
    """Forecast tomorrow, store it, then update the files of the dashboard."""
    hours = warehouse.read_mart("fct_demand_hourly")
    publish.store_forecast(root, forecast_tomorrow(hours, now))
    publish.write_history(root, hours, warehouse.read_mart("fct_generation_daily"))
    publish.write_status(root, hours, now)


def run_backtest(root: Path, warehouse: Warehouse, year: int, now: datetime) -> None:
    """Replay a year up to yesterday and publish the forecasts with their scores."""
    hours = warehouse.read_mart("fct_demand_hourly")
    yesterday = pd.Timestamp(now).tz_convert("Europe/Paris").date() - timedelta(days=1)
    result = backtest(hours, date(year, 1, 1), min(date(year, 12, 31), yesterday))
    scores = score_table(result)
    publish.write_backtest(root, year, result, scores)
    print(scores[scores["grouped_by"] == "all"].round(2).to_string(index=False))


def compare(warehouse: Warehouse) -> None:
    """Score every candidate model on 2025. The later years play no part in the choice."""
    hours = warehouse.read_mart("fct_demand_hourly")
    hours = hours[pd.DatetimeIndex(hours["local_date"]).year <= 2025]
    for name, make_model in CANDIDATES.items():
        result = backtest(hours, date(2025, 1, 1), date(2025, 12, 31), "MS", make_model)
        scores = score_table(result).query("grouped_by == 'all' and forecast == 'model'").iloc[0]
        print(f"{name:26} {scores['mae_mw']:6.0f} MW  {scores['mape_pct']:.2f}%")


def parse_month(text: str) -> date:
    return date.fromisoformat(f"{text}-01")


def main() -> int:
    now = datetime.now(UTC)
    parser = argparse.ArgumentParser(prog="python -m elec_fr")
    parser.add_argument("--archive", type=Path, default=Path("data"), help="default: data")
    commands = parser.add_subparsers(dest="command", required=True)
    daily = commands.add_parser("daily", help="refresh recent months and pick up corrections")
    backfill = commands.add_parser("backfill", help="download a range of months")
    loader = commands.add_parser("load", help="load archived months into BigQuery raw")
    commands.add_parser("renew", help="recreate the raw tables if incomplete or expiring soon")
    commands.add_parser("forecast", help="forecast tomorrow and update the dashboard files")
    replay = commands.add_parser("backtest", help="replay a year of forecasts and score them")
    replay.add_argument("--year", type=int, default=now.year)
    commands.add_parser("compare", help="compare the candidate models on 2025")
    for command in (daily, backfill):
        command.add_argument("--load", action="store_true", help="also load changes into BigQuery")
    for command in (backfill, loader):
        command.add_argument("--start", type=parse_month, default=FIRST_MONTH, metavar="YYYY-MM")
        command.add_argument("--end", type=parse_month, default=now.date(), metavar="YYYY-MM")
    loader.add_argument(
        "--rebuild",
        action="store_true",
        help="recreate the tables from the whole archive (`renew` does it when needed)",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.command == "load":
        load(args.archive, args.start, args.end, Warehouse(), args.rebuild)
        return 0
    if args.command == "renew":
        warehouse = Warehouse()
        if needs_renewal(args.archive, warehouse, now):
            load(args.archive, FIRST_MONTH, now.date(), warehouse, rebuild=True)
        return 0
    if args.command == "forecast":
        forecast(args.archive, Warehouse(), now)
        return 0
    if args.command == "backtest":
        run_backtest(args.archive, Warehouse(), args.year, now)
        return 0
    if args.command == "compare":
        compare(Warehouse())
        return 0
    if args.command == "daily":
        targets = months_to_refresh(args.archive, now)
    else:
        targets = [(s, m) for s in SOURCES for m in month_range(args.start, args.end)]
    return 0 if refresh(args.archive, targets, now, Warehouse() if args.load else None) else 1


if __name__ == "__main__":
    sys.exit(main())
