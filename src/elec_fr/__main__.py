"""Command line: python -m elec_fr {daily,backfill,load,renew} --help"""

import argparse
import logging
import os
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pyarrow as pa
from google.api_core.exceptions import NotFound
from google.cloud import bigquery

from elec_fr import archive, eco2mix, open_meteo
from elec_fr.months import month_range
from elec_fr.warehouse import load_table

log = logging.getLogger("elec_fr")

# The name is both the archive folder and the BigQuery table in `raw`.
SOURCES = {"eco2mix": eco2mix, "open_meteo": open_meteo}
FIRST_MONTH = date(2024, 1, 1)
RECENT = timedelta(days=10)
RENEW_BEFORE = timedelta(days=15)  # leaves two weeks to fix a failing pipeline


class Warehouse:
    """The `raw` dataset of the project named by GCP_PROJECT_ID."""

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
    weather = since_last_run("open_meteo", now.date() + timedelta(days=1))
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
    commands.add_parser("renew", help="recreate the raw tables if they expire soon")
    for command in (daily, backfill):
        command.add_argument("--load", action="store_true", help="also load changes into BigQuery")
    for command in (backfill, loader):
        command.add_argument("--start", type=parse_month, default=FIRST_MONTH, metavar="YYYY-MM")
        command.add_argument("--end", type=parse_month, default=now.date(), metavar="YYYY-MM")
    loader.add_argument(
        "--rebuild",
        action="store_true",
        help="recreate the tables from the whole archive (needed at least every 60 days)",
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
    if args.command == "daily":
        targets = months_to_refresh(args.archive, now)
    else:
        targets = [(s, m) for s in SOURCES for m in month_range(args.start, args.end)]
    return 0 if refresh(args.archive, targets, now, Warehouse() if args.load else None) else 1


if __name__ == "__main__":
    sys.exit(main())
