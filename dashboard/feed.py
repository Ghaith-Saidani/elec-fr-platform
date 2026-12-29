"""Download the published files and prepare the tables shown by the app.

Nothing here depends on Streamlit. Times stay in UTC, and Paris time is used only to
choose days and to write labels.
"""

import json
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

import pandas as pd
import requests

BASE_URL = "https://raw.githubusercontent.com/Ghaith-Saidani/elec-fr-platform/data/dashboard"
PARIS = ZoneInfo("Europe/Paris")
BACKTEST_YEAR = 2026
RECENT_DAYS = 30

# The pipeline runs once a day and GitHub may start it a few hours late.
MAX_UPDATE_AGE = timedelta(hours=36)
MAX_DEMAND_AGE = timedelta(hours=48)

DEMAND = ["hour_utc", "demand_mw", "baseline_mw", "rte_forecast_mw"]
FORECAST = ["hour_utc", "forecast_mw", "rte_forecast_mw", "made_at_utc"]
BACKTEST = ["hour_utc", "demand_mw", "forecast_mw", "baseline_mw", "rte_forecast_mw"]
SCORES = ["grouped_by", "group", "forecast", "hours", "mae_mw", "mape_pct", "bias_mw"]

# Source shown in the app -> columns of the file.
SOURCES = {
    "nuclear": ["nuclear_mw"],
    "wind": ["wind_mw"],
    "solar": ["solar_mw"],
    "hydro": ["hydro_mw"],
    "bioenergy": ["bioenergy_mw"],
    "fossil": ["gas_mw", "coal_mw", "oil_mw"],
}
RENEWABLE = ["wind", "solar", "hydro", "bioenergy"]
GENERATION = [
    "local_date",
    *(column for columns in SOURCES.values() for column in columns),
    "net_imports_mw",
    "co2_g_per_kwh",
]

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Snapshot:
    """Everything the app reads. A missing file gives an empty table."""

    status: dict[str, pd.Timestamp]
    demand: pd.DataFrame
    forecast: pd.DataFrame
    generation: pd.DataFrame
    backtest: pd.DataFrame
    scores: pd.DataFrame
    failed: tuple[str, ...]  # files that exist but could not be downloaded or read


# --- Download ---------------------------------------------------------------------------


def download(path: str) -> bytes | None:
    """Content of a published file, or None if it does not exist."""
    response = requests.get(f"{BASE_URL}/{path}", timeout=10)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.content


def read_table(path: str, content: bytes, columns: list[str]) -> pd.DataFrame:
    """Parse a file and keep the columns we use. Raises if one is missing."""
    buffer = BytesIO(content)
    table = pd.read_parquet(buffer) if path.endswith(".parquet") else pd.read_csv(buffer)
    table = table[columns].copy()
    for column in columns:
        if column.endswith("_utc"):
            table[column] = pd.to_datetime(table[column], utc=True).astype("datetime64[us, UTC]")
        elif column.endswith(("_mw", "_pct", "_per_kwh")):
            # An empty column is read as text or null: this makes it a column of NaN.
            table[column] = pd.to_numeric(table[column]).astype(float)
    return table


def read_status(content: bytes) -> dict[str, pd.Timestamp]:
    raw = json.loads(content)
    return {
        key: pd.Timestamp(raw[key]).tz_convert("UTC")
        for key in ("updated_at_utc", "last_demand_hour_utc")
    }


def months(first: date, last: date) -> list[str]:
    """Every month from `first` to `last`, as YYYY-MM."""
    return [str(month) for month in pd.period_range(first, last, freq="M")]


def load(today: date, fetch: Callable[[str], bytes | None] | None = None) -> Snapshot:
    """Download the recent files and the backtest, in parallel."""
    fetch = fetch or download
    # Two extra days: tomorrow, and the last evening of the month, already in the next UTC file.
    recent = months(today - timedelta(days=RECENT_DAYS + 1), today + timedelta(days=2))
    groups = {
        "demand": ([f"demand/{month}.parquet" for month in recent], DEMAND),
        "forecast": ([f"forecast/{month}.csv" for month in recent], FORECAST),
        "generation": ([f"generation/{month}.parquet" for month in recent], GENERATION),
        "backtest": ([f"backtest/{BACKTEST_YEAR}.parquet"], BACKTEST),
        "scores": ([f"backtest/{BACKTEST_YEAR}-scores.csv"], SCORES),
    }
    failed = []

    def attempt(path: str) -> bytes | None:
        try:
            return fetch(path)
        except requests.RequestException:
            log.exception("Download failed: %s", path)
            failed.append(path)
            return None

    paths = ["status.json", *(path for files, _ in groups.values() for path in files)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        contents = dict(zip(paths, pool.map(attempt, paths), strict=True))

    def parse(path: str, parser: Callable, empty):
        content = contents[path]
        if content is None:
            return empty
        try:
            return parser(content)
        except Exception:  # Whatever is wrong with one file, the others are still shown.
            log.exception("Unreadable file: %s", path)
            failed.append(path)
            return empty

    tables = {}
    for name, (files, columns) in groups.items():
        parts = [
            parse(path, lambda content, p=path, c=columns: read_table(p, content, c), None)
            for path in files
        ]
        parts = [part for part in parts if part is not None and len(part)]
        tables[name] = (
            pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=columns)
        )
    return Snapshot(
        status=parse("status.json", read_status, {}), failed=tuple(sorted(failed)), **tables
    )


# --- Dates ------------------------------------------------------------------------------


def now() -> datetime:
    return datetime.now(UTC)


def paris_day(hours: pd.Series) -> pd.Series:
    """Calendar day in Paris of each UTC hour."""
    if hours.empty:
        return pd.Series(dtype=object)
    return hours.dt.tz_convert(PARIS).dt.date


def day_hours(first: date, last: date) -> pd.DatetimeIndex:
    """Every UTC hour of the Paris days `first` to `last`: 23, 24 or 25 a day."""
    start = pd.Timestamp(first, tz=PARIS)
    end = pd.Timestamp(last + timedelta(days=1), tz=PARIS)
    return pd.date_range(
        start.tz_convert("UTC"), end.tz_convert("UTC"), freq="h", inclusive="left", unit="us"
    )


def is_stale(status: dict[str, pd.Timestamp], now: datetime) -> bool:
    """True if the pipeline has not run, or the source has not sent demand, for too long."""
    return bool(status) and (
        now - status["updated_at_utc"] > MAX_UPDATE_AGE
        or now - status["last_demand_hour_utc"] > MAX_DEMAND_AGE
    )


# --- Tables shown by the app ------------------------------------------------------------


def next_forecast(snapshot: Snapshot) -> tuple[date, pd.DataFrame] | None:
    """The last day forecast live, with the measured demand of the day before.

    One row per hour of the two days. Forecasts are kept only for the target day.
    """
    if snapshot.forecast.empty:
        return None
    target = paris_day(snapshot.forecast["hour_utc"]).max()
    hours = day_hours(target - timedelta(days=1), target)
    table = (
        pd.DataFrame({"hour_utc": hours})
        .merge(snapshot.demand.astype({"hour_utc": hours.dtype}), how="left", on="hour_utc")
        .merge(snapshot.forecast, how="left", on="hour_utc", suffixes=("", "_seen"))
    )
    # RTE often publishes after our run: the demand file may have it when the forecast does not.
    table["rte_forecast_mw"] = (
        table["rte_forecast_mw"].astype(float).fillna(table["rte_forecast_mw_seen"])
    )
    before = paris_day(table["hour_utc"]) < target
    table.loc[before, ["forecast_mw", "baseline_mw", "rte_forecast_mw"]] = None
    return target, table[["hour_utc", "demand_mw", "forecast_mw", "baseline_mw", "rte_forecast_mw"]]


def live_results(snapshot: Snapshot) -> pd.DataFrame:
    """Live forecasts whose hour has been measured since. Never contains the backtest."""
    if snapshot.forecast.empty or snapshot.demand.empty:
        return pd.DataFrame(columns=BACKTEST)
    table = snapshot.forecast[["hour_utc", "forecast_mw"]].merge(
        snapshot.demand, on="hour_utc", validate="one_to_one"
    )
    return table.dropna(subset=["demand_mw"])[BACKTEST].reset_index(drop=True)


def score(table: pd.DataFrame) -> pd.DataFrame:
    """MAE and MAPE of each forecast, on the hours where all of them exist."""
    complete = table.dropna()
    demand = complete["demand_mw"]
    rows = []
    for name, column in (
        ("model", "forecast_mw"),
        ("rte", "rte_forecast_mw"),
        ("baseline", "baseline_mw"),
    ):
        error = (complete[column] - demand).abs()
        rows.append(
            {
                "forecast": name,
                "hours": len(complete),
                "mae_mw": error.mean(),
                "mape_pct": (error / demand).mean() * 100,
            }
        )
    return pd.DataFrame(rows)


def last_days(table: pd.DataFrame, last: date, days: int) -> pd.DataFrame:
    """Hours of the `days` Paris days that end with `last`. Missing hours are empty rows."""
    hours = pd.DataFrame({"hour_utc": day_hours(last - timedelta(days=days - 1), last)})
    return hours.merge(table, how="left", on="hour_utc")


def published_scores(scores: pd.DataFrame, grouped_by: str, group: str) -> pd.DataFrame:
    """Scores of one group of the backtest, indexed by forecast."""
    chosen = scores[(scores["grouped_by"] == grouped_by) & (scores["group"] == group)]
    return chosen.set_index("forecast")


def generation_mix(generation: pd.DataFrame, days: int = RECENT_DAYS) -> pd.DataFrame:
    """Average power by source for the last days, one row per complete day."""
    if generation.empty:
        return pd.DataFrame()
    mix = pd.DataFrame({"local_date": pd.to_datetime(generation["local_date"]).dt.date})
    for source, columns in SOURCES.items():
        mix[source] = generation[columns].sum(axis=1, min_count=len(columns))
    total = mix[list(SOURCES)].sum(axis=1)
    mix["nuclear_share"] = mix["nuclear"] / total
    mix["renewable_share"] = mix[RENEWABLE].sum(axis=1) / total
    mix["net_exports_mw"] = -generation["net_imports_mw"]
    mix["co2_g_per_kwh"] = generation["co2_g_per_kwh"]
    return mix.sort_values("local_date").tail(days).reset_index(drop=True)
