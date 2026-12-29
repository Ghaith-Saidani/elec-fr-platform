"""The daily forecast: every hour of tomorrow, from data available at 00:00 today (Paris)."""

from datetime import datetime

import pandas as pd

from elec_fr.api import DataError
from elec_fr.backtest import DAY, train_and_predict
from elec_fr.features import build_features, require_complete
from elec_fr.model import NAME

PARIS = "Europe/Paris"
MIN_TRAINING_DAYS = 365  # one full year, so that every season has been seen
PLAUSIBLE_MW = (25_000, 105_000)  # same range as the dbt tests


def forecast_tomorrow(hours: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Train on everything known at the cutoff and return tomorrow's forecast.

    Raise DataError if an input is missing or the result is not plausible.
    """
    cutoff = pd.Timestamp(now).tz_convert(PARIS).normalize()
    today = cutoff.tz_localize(None)
    tomorrow = today + DAY
    dates = pd.DatetimeIndex(hours["local_date"])

    # 23, 24 or 25 hours, depending on clock changes.
    expected = pd.date_range(
        tomorrow.tz_localize(PARIS), (tomorrow + DAY).tz_localize(PARIS), freq="h", inclusive="left"
    ).tz_convert("UTC")
    target = pd.Series(dates == tomorrow, index=hours.index)
    if list(hours.loc[target, "hour_utc"]) != list(expected):
        raise DataError(f"{tomorrow:%Y-%m-%d}: {target.sum()} hours instead of {len(expected)}")

    # The features tolerate one missing hour in the past, but the most recent one must be real.
    last_hour = cutoff.tz_convert("UTC") - pd.Timedelta(hours=1)
    if hours.loc[hours["hour_utc"] == last_hour, "demand_mw"].notna().sum() != 1:
        raise DataError(f"No demand yet at {last_hour}, the last hour before the cutoff")

    features = build_features(hours)
    require_complete(features[target])
    last_training_day = today - DAY
    known = features.notna().all(axis=1) & hours["demand_mw"].notna()
    training_days = dates[known & (dates <= last_training_day)].nunique()
    if training_days < MIN_TRAINING_DAYS:
        raise DataError(f"Only {training_days} complete days to train on")

    forecast = train_and_predict(hours, features, target, last_training_day)
    if not ((forecast > PLAUSIBLE_MW[0]) & (forecast < PLAUSIBLE_MW[1])).all():
        raise DataError(f"Forecast out of range: {forecast.min():.0f} to {forecast.max():.0f} MW")

    rows = hours.loc[target, ["hour_utc", "local_time", "rte_forecast_mw"]]
    return pd.DataFrame(
        {
            "hour_utc": rows["hour_utc"],
            "local_time": rows["local_time"],
            "forecast_mw": forecast.round().astype(int),
            # As known when the forecast was made. Empty if RTE had not published it yet.
            "rte_forecast_mw": rows["rte_forecast_mw"].round().astype("Int64"),
            "cutoff_utc": cutoff.tz_convert("UTC"),
            "made_at_utc": pd.Timestamp(now).tz_convert("UTC").floor("s"),
            "model": NAME,
        }
    ).reset_index(drop=True)
