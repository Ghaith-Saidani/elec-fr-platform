"""Features of the demand forecast, shared by the backtest and the daily run.

On day D we forecast every hour of day D+1. The cutoff is 00:00 in Paris on day D:
the last demand we may use is the one of day D-1, which is two days before the
target. Every demand lag below is therefore at least two days. Weather and holidays may be
closer, because the temperature is a forecast made two days ahead and the calendar is known.

Everything is indexed by (local date, local hour), because people follow the clock.
"""

import pandas as pd

from elec_fr.api import DataError

LAST_KNOWN = 2  # days between the target and the last complete day before the cutoff
WEEK = 7
HEATING_BELOW = 16  # °C: colder than this, demand rises
COOLING_ABOVE = 20  # °C: warmer than this, demand rises too
HOURS = range(24)


def by_day_and_hour(hours: pd.DataFrame, column: str) -> pd.DataFrame:
    """Turn a column into a table with one row per local date and one column per local hour.

    The hour repeated in autumn is averaged. One missing hour alone, such as the one that
    does not exist in spring, takes the value of the hour before: never the one after,
    which could lie beyond the cutoff. Longer gaps stay empty.
    """
    days = pd.DatetimeIndex(hours["local_date"])
    table = hours.pivot_table(
        index=days, columns="local_hour", values=column, aggfunc="mean", dropna=False
    )
    table = table.reindex(index=pd.date_range(days.min(), days.max()), columns=HOURS)
    line = table.stack(future_stack=True)
    previous = line.shift(1)
    return line.where(line.notna(), previous).unstack()


def build_features(hours: pd.DataFrame) -> pd.DataFrame:
    """Return one row of features per row of `hours`, with the same index.

    `hours` has the columns of `marts.fct_demand_hourly`. A row with an unknown input
    has a missing feature: training leaves it out, and the daily run refuses it.
    """
    demand = by_day_and_hour(hours, "demand_mw")
    temperature = by_day_and_hour(hours, "temperature_forecast_c")
    heating = (HEATING_BELOW - temperature).clip(lower=0)
    cooling = (temperature - COOLING_ABOVE).clip(lower=0)

    # One value per local date and hour.
    hourly = {
        # Demand at the same hour: last known day, last week, and what is needed to compare them.
        "demand_2d": demand.shift(LAST_KNOWN),
        "demand_7d": demand.shift(WEEK),
        "demand_9d": demand.shift(LAST_KNOWN + WEEK),
        "demand_14d": demand.shift(2 * WEEK),
        # Weather of the target hour, and weather behind the demand values above.
        "temperature": temperature,
        "heating": heating,
        "cooling": cooling,
        "heating_2d": heating.shift(LAST_KNOWN),
        "heating_7d": heating.shift(WEEK),
        "cooling_7d": cooling.shift(WEEK),
    }

    # One value per local date. Buildings cool slowly, so the whole day before matters too.
    day_demand = demand.mean(axis=1, skipna=False)
    day_heating = heating.mean(axis=1, skipna=False)
    dates = demand.index
    holiday = hours.groupby(pd.DatetimeIndex(hours["local_date"]))["is_holiday"].first()
    holiday = holiday.reindex(dates).astype(float)
    month_day = dates.month * 100 + dates.day
    christmas = pd.Series(((month_day >= 1222) | (month_day <= 102)).astype(float), index=dates)
    daily = {
        "day_demand_2d": day_demand.shift(LAST_KNOWN),
        "day_demand_9d": day_demand.shift(LAST_KNOWN + WEEK),
        "day_heating": day_heating,
        "day_heating_1d": day_heating.shift(1),
        "day_heating_2d": day_heating.shift(LAST_KNOWN),
        "day_heating_7d": day_heating.shift(WEEK),
        "holiday": holiday,
        "holiday_1d": holiday.shift(1),
        "holiday_2d": holiday.shift(LAST_KNOWN),
        "holiday_7d": holiday.shift(WEEK),
        "holiday_on_weekend": holiday * (dates.day_of_week >= 5),
        "christmas": christmas,
        "christmas_7d": christmas.shift(WEEK),
    }
    for number, name in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday"]):
        daily[name] = pd.Series((dates.day_of_week == number).astype(float), index=dates)
    daily["saturday"] = pd.Series((dates.day_of_week == 5).astype(float), index=dates)

    keys = pd.MultiIndex.from_arrays([pd.DatetimeIndex(hours["local_date"]), hours["local_hour"]])
    columns = {name: table.stack(future_stack=True).reindex(keys) for name, table in hourly.items()}
    columns |= {name: series.reindex(keys.get_level_values(0)) for name, series in daily.items()}
    return pd.DataFrame(
        {name: values.to_numpy() for name, values in columns.items()}, index=hours.index
    )


def require_complete(features: pd.DataFrame) -> None:
    """Raise DataError naming the features that are missing."""
    missing = features.isna().sum()
    if missing.any():
        details = ", ".join(f"{name} ({count} h)" for name, count in missing[missing > 0].items())
        raise DataError(f"Missing inputs for the forecast: {details}")
