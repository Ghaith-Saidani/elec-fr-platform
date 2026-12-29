"""The backtest replays the past without knowing what came next."""

import numpy as np
import pandas as pd
import pytest
from conftest import on, scramble_after_cutoff

from elec_fr.backtest import FORECASTS, backtest, comparable, score, score_table
from elec_fr.model import CANDIDATES


@pytest.mark.parametrize("target", ["2025-07-16", "2025-10-26", "2026-03-29"])
def test_values_after_the_cutoff_change_no_prediction(hours, target):
    before = backtest(hours, target, target)
    after = backtest(scramble_after_cutoff(hours, target), target, target)
    assert before["forecast_mw"].notna().all()
    pd.testing.assert_series_equal(before["forecast_mw"], after["forecast_mw"])


def test_the_rte_correction_only_uses_past_errors(hours):
    changed = hours.copy()
    dates = pd.DatetimeIndex(hours["local_date"])
    changed.loc[dates >= pd.Timestamp("2025-07-15"), "demand_mw"] = 99_999.0
    before = backtest(hours, "2025-07-16", "2025-07-16")["rte_corrected_mw"]
    after = backtest(changed, "2025-07-16", "2025-07-16")["rte_corrected_mw"]
    pd.testing.assert_series_equal(before, after)
    # The synthetic RTE forecast is 900 MW too low, and the correction removes that.
    result = backtest(hours, "2025-07-01", "2025-07-31", "MS")
    assert score(result["demand_mw"], result["rte_forecast_mw"])["bias_mw"] < -800
    assert abs(score(result["demand_mw"], result["rte_corrected_mw"])["bias_mw"]) < 100


def test_every_block_is_trained_on_days_before_its_cutoff(hours, monkeypatch):
    calls = []

    def spy(hours, features, target, last_training_day, make_model):
        first_target = pd.DatetimeIndex(hours.loc[target, "local_date"]).min()
        calls.append((first_target - last_training_day).days)
        return np.zeros(target.sum())

    monkeypatch.setattr("elec_fr.backtest.train_and_predict", spy)
    result = backtest(hours, "2025-06-01", "2025-06-10", "3D")
    assert calls == [2, 2, 2, 2]
    assert result["forecast_mw"].notna().sum() == 240


@pytest.mark.parametrize("make_model", CANDIDATES.values(), ids=CANDIDATES)
def test_candidates_learn_the_synthetic_demand(hours, make_model):
    result = backtest(hours, "2025-12-01", "2025-12-10", "MS", make_model)
    model = score(result["demand_mw"], result["forecast_mw"])["mae_mw"]
    # The candidate without weather cannot follow the synthetic temperature noise.
    assert model < 5_000


def test_score_by_hand():
    demand = pd.Series([100.0, 200.0])
    assert score(demand, pd.Series([110.0, 160.0])) == {
        "hours": 2,
        "mae_mw": 25.0,  # (10 + 40) / 2
        "mape_pct": pytest.approx(15.0),  # (10% + 20%) / 2
        "bias_mw": -15.0,  # (10 - 40) / 2
    }


def test_every_forecast_is_scored_on_the_same_hours(hours):
    result = backtest(hours, "2025-07-01", "2025-07-02", "MS")
    index = result.index
    result.loc[index[0], "rte_forecast_mw"] = np.nan
    result.loc[index[1], "demand_mw"] = np.nan
    result.loc[index[2], "forecast_mw"] = np.nan
    assert len(comparable(result)) == 48 - 3

    scores = score_table(result)
    overall = scores[scores["grouped_by"] == "all"]
    assert set(overall["forecast"]) == set(FORECASTS.values())
    assert (overall["hours"] == 45).all()
    by_group = scores.groupby(["grouped_by", "forecast"])["hours"].sum()
    assert (by_group == 45).all()


def test_an_hour_without_inputs_gets_no_forecast(hours):
    hours.loc[on(hours, "2025-07-16"), "temperature_forecast_c"] = np.nan
    result = backtest(hours, "2025-07-15", "2025-07-16")
    assert result["forecast_mw"].notna().sum() == 24
