"""Rolling backtest: replay past days as if each forecast had been made on time.

For every day, the model is trained again on the days before the cutoff, exactly like the
daily run. Nothing is split at random: the training data is always older than the forecast.
"""

from datetime import date

import pandas as pd

from elec_fr.features import LAST_KNOWN, build_features, by_day_and_hour
from elec_fr.model import HourlyRidge

DAY = pd.Timedelta(days=1)
COLD_DAY = 5  # °C, average temperature forecast of the day
RTE_CORRECTION_DAYS = 28

# Column of each forecast in the results, and its name in the scores.
FORECASTS = {
    "forecast_mw": "model",
    "baseline_mw": "baseline",
    "rte_forecast_mw": "rte",
    "rte_corrected_mw": "rte_corrected",
}


def train_and_predict(hours, features, target, last_training_day, make_model=HourlyRidge):
    """Train on complete rows up to `last_training_day`, then predict the rows in `target`."""
    dates = pd.DatetimeIndex(hours["local_date"])
    known = features.notna().all(axis=1) & hours["demand_mw"].notna()
    train = known & (dates <= last_training_day)
    model = make_model().fit(
        features[train], hours.loc[train, "local_hour"], hours.loc[train, "demand_mw"]
    )
    return model.predict(features[target], hours.loc[target, "local_hour"])


def backtest(
    hours: pd.DataFrame, first: date | str, last: date | str, retrain="D", make_model=HourlyRidge
) -> pd.DataFrame:
    """Forecast every hour from `first` to `last` (local dates). Return forecasts and demand.

    `retrain` is how often the model is trained again, as a pandas frequency.
    """
    features = build_features(hours)
    complete = features.notna().all(axis=1)
    dates = pd.DatetimeIndex(hours["local_date"])
    first, last = pd.Timestamp(first), pd.Timestamp(last)
    starts = pd.date_range(first, last, freq=retrain)

    forecast = pd.Series(float("nan"), index=hours.index)
    for start, end in zip(starts, [*starts[1:], last + DAY], strict=True):
        target = complete & (dates >= start) & (dates < end)
        if target.any():
            # The cutoff is 00:00 the day before `start`, so the last known day is one earlier.
            last_training_day = start - LAST_KNOWN * DAY
            forecast[target] = train_and_predict(
                hours, features, target, last_training_day, make_model
            )
    result = hours.assign(forecast_mw=forecast, rte_corrected_mw=correct_rte(hours))
    return result[(dates >= first) & (dates <= last)]


def correct_rte(hours: pd.DataFrame) -> pd.Series:
    """RTE's forecast minus its average error at that hour over the last 28 known days.

    RTE's published forecast is lower than the measured demand on average. A trained model
    learns such an offset by itself, so this makes the comparison fairer to RTE.
    """
    error = by_day_and_hour(
        hours.assign(error=hours["rte_forecast_mw"] - hours["demand_mw"]), "error"
    )
    usual = error.shift(LAST_KNOWN).rolling(RTE_CORRECTION_DAYS, min_periods=14).mean()
    keys = pd.MultiIndex.from_arrays([pd.DatetimeIndex(hours["local_date"]), hours["local_hour"]])
    return hours["rte_forecast_mw"] - usual.stack(future_stack=True).reindex(keys).to_numpy()


def score(demand: pd.Series, forecast: pd.Series) -> dict[str, float]:
    """MAE and bias in MW, MAPE in %. A negative bias means that the forecast is too low."""
    error = forecast - demand
    return {
        "hours": len(error),
        "mae_mw": error.abs().mean(),
        "mape_pct": 100 * (error.abs() / demand).mean(),
        "bias_mw": error.mean(),
    }


def comparable(result: pd.DataFrame) -> pd.DataFrame:
    """Keep the hours where demand and every forecast exist, so that all are judged alike."""
    return result.dropna(subset=["demand_mw", *FORECASTS])


def score_table(result: pd.DataFrame) -> pd.DataFrame:
    """Scores of every forecast on the same hours: overall and by group."""
    rows = comparable(result)
    temperature = rows.groupby("local_date")["temperature_forecast_c"].transform("mean")
    groups = {
        "all": pd.Series("all", index=rows.index),
        "month": rows["local_month"],
        "hour": rows["local_hour"],
        "holiday": rows["is_holiday"].map({True: "yes", False: "no"}),
        "cold_day": (temperature < COLD_DAY).map({True: "yes", False: "no"}),
        "data_status": rows["data_status"],
    }
    return pd.DataFrame(
        {"grouped_by": name, "group": str(value), "forecast": label}
        | score(part["demand_mw"], part[column])
        for name, group in groups.items()
        for value, part in rows.groupby(group)
        for column, label in FORECASTS.items()
    )
