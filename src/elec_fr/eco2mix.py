"""French electricity demand and generation (RTE éco2mix, published by ODRÉ).

Clock changes in the source (rows are built from local time, 96 per day):
- spring: the local hour 02:00-02:45 does not exist, yet it is published with the
  same UTC times as 03:00-03:45. We keep the 03:xx rows, which are the real ones.
- autumn: the hour repeated on the clock is published once, so 00:00-00:45 UTC is
  missing. We leave the gap visible instead of inventing values.
"""

import logging
from datetime import date, datetime, timedelta
from typing import Any

import pyarrow as pa

from elec_fr.api import DataError, get_json
from elec_fr.months import next_month, utc_midnight

log = logging.getLogger(__name__)

URL = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/{}/exports/json"
DATASETS = ("eco2mix-national-tr", "eco2mix-national-cons-def")

FINAL = "Données définitives"
# From least to most reliable.
NATURES = ("Données temps réel", "Données consolidées", FINAL)

NUMBERS = (
    "consommation",
    "prevision_j1",
    "prevision_j",
    "nucleaire",
    "gaz",
    "charbon",
    "fioul",
    "hydraulique",
    "eolien",
    "solaire",
    "bioenergies",
    "pompage",
    "ech_physiques",
    "taux_co2",
)
SCHEMA = pa.schema(
    [
        pa.field("date_heure", pa.timestamp("ms", tz="UTC"), nullable=False),
        pa.field("nature", pa.string(), nullable=False),
        *(pa.field(name, pa.int64()) for name in NUMBERS),
    ]
)

STEP = timedelta(minutes=15)
PUBLICATION_DELAY = timedelta(hours=6)  # real-time data normally arrives within the hour
MAX_MISSING_DEMAND = 0.05


def fetch_month(month: date, now: datetime) -> pa.Table:
    """Download, merge and validate one UTC month."""
    start, end = utc_midnight(month), utc_midnight(next_month(month))
    params = {
        "select": ",".join(("date_heure", "heure", "nature", *NUMBERS)),
        "where": f"date_heure>='{start:%Y-%m-%dT%H:%M:%SZ}' "
        f"and date_heure<'{end:%Y-%m-%dT%H:%M:%SZ}'",
        "timezone": "UTC",
    }
    records = [row for name in DATASETS for row in get_json(URL.format(name), params)]
    rows = merge(records)
    validate(rows, start, end, now)
    return pa.Table.from_pylist(rows, schema=SCHEMA)


def merge(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep one typed row per UTC time: the most reliable, then the latest local hour."""
    best: dict[datetime, dict[str, Any]] = {}
    for record in sorted(records, key=lambda r: (NATURES.index(r["nature"]), r["heure"])):
        time = datetime.fromisoformat(record["date_heure"])
        best[time] = {
            "date_heure": time,
            "nature": record["nature"],
            **{name: to_int(record[name]) for name in NUMBERS},
        }
    return [best[time] for time in sorted(best)]


def to_int(value: Any) -> int | None:
    """Convert a number that the API may send as a string. Anything else is an error."""
    if value is None:
        return None
    number = float(value)
    if not number.is_integer():
        raise DataError(f"Expected a whole number, got {value!r}")
    return int(number)


def validate(rows: list[dict[str, Any]], start: datetime, end: datetime, now: datetime) -> None:
    """Raise DataError unless every past quarter-hour is there and demand is nearly complete."""
    if not rows:
        raise DataError(f"éco2mix {start:%Y-%m}: no rows")
    if rows[0]["date_heure"] < start or rows[-1]["date_heure"] >= end:
        raise DataError(f"éco2mix {start:%Y-%m}: rows outside the month")

    demand = {row["date_heure"]: row["consommation"] for row in rows}
    due = []
    time = start
    while time < min(end, now - PUBLICATION_DELAY):
        if not is_lost_autumn_hour(time):
            due.append(time)
        time += STEP

    missing = [time for time in due if time not in demand]
    if missing:
        raise DataError(f"éco2mix {start:%Y-%m}: {len(missing)} rows missing from {missing[0]}")

    # Consolidated data only has demand every half-hour.
    half_hours = [time for time in due if time.minute in (0, 30)]
    empty = [time for time in half_hours if demand[time] is None]
    if len(empty) > MAX_MISSING_DEMAND * len(half_hours):
        raise DataError(f"éco2mix {start:%Y-%m}: demand missing for {len(empty)} half-hours")
    if empty:
        log.warning("éco2mix %s: no demand at %s", f"{start:%Y-%m}", ", ".join(map(str, empty)))


def is_lost_autumn_hour(time: datetime) -> bool:
    """True for 00:00-00:45 UTC on the last Sunday of October."""
    return time.month == 10 and time.day >= 25 and time.weekday() == 6 and time.hour == 0
