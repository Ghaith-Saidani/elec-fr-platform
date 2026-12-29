"""Synthetic version of `marts.fct_demand_hourly`, with real calendar days and clock changes."""

import numpy as np
import pandas as pd
import pytest

PARIS = "Europe/Paris"


def make_hours(first: str, last: str) -> pd.DataFrame:
    """Every hour of the local days `first` to `last`, all filled in."""
    utc = pd.date_range(
        pd.Timestamp(first, tz=PARIS),
        pd.Timestamp(last, tz=PARIS) + pd.DateOffset(days=1),
        freq="h",
        inclusive="left",
    ).tz_convert("UTC")
    local = utc.tz_convert(PARIS).tz_localize(None)
    rng = np.random.default_rng(0)
    temperature = 12 - 10 * np.cos(2 * np.pi * local.day_of_year / 365) + rng.normal(0, 2, len(utc))
    demand = (
        45_000
        + 6_000 * np.sin(2 * np.pi * (local.hour - 6) / 24)
        + 2_000 * np.clip(16 - temperature, 0, None)
        - 5_000 * (local.day_of_week >= 5)
        + rng.normal(0, 300, len(utc))
    )
    return pd.DataFrame(
        {
            "hour_utc": utc,
            "local_time": local,
            "local_date": local.date,
            "local_hour": local.hour,
            "local_month": local.month,
            "is_holiday": (local.month == 5) & (local.day == 1),
            "data_status": "final",
            "demand_mw": demand.to_numpy(),
            "baseline_mw": demand.to_numpy() + 1_000,
            "rte_forecast_mw": demand.to_numpy() - 900 + rng.normal(0, 300, len(utc)),
            "temperature_forecast_c": temperature.to_numpy(),
        }
    )


@pytest.fixture(scope="session")
def _all_hours():
    return make_hours("2024-06-01", "2026-04-10")


@pytest.fixture
def hours(_all_hours):
    return _all_hours.copy()


def on(hours: pd.DataFrame, day: str) -> pd.Series:
    """True on the rows of a local day."""
    return pd.DatetimeIndex(hours["local_date"]) == pd.Timestamp(day)


def scramble_after_cutoff(hours: pd.DataFrame, target: str) -> pd.DataFrame:
    """Change everything that is not known at the cutoff of the forecast for `target`.

    The cutoff is 00:00 the day before. The temperature of the target day and of the day before
    is a forecast issued about two days ahead, so it is known.
    """
    changed = hours.copy()
    dates = pd.DatetimeIndex(changed["local_date"])
    after_cutoff = dates >= pd.Timestamp(target) - pd.Timedelta(days=1)
    for column in ("demand_mw", "rte_forecast_mw", "baseline_mw"):
        changed.loc[after_cutoff, column] = 99_999.0
    changed.loc[dates > pd.Timestamp(target), "temperature_forecast_c"] = 45.0
    changed.loc[dates > pd.Timestamp(target), "is_holiday"] = True
    return changed
