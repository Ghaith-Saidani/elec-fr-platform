# Phase 4 report: demand forecast

29 December 2026. Code: [pull request 9](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/9), with a fix and the run results in [pull request 10](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/10).

## Summary

Every day, the pipeline forecasts the electricity demand of each hour of tomorrow and publishes it with the time it was made. The model is a ridge regression, trained again every day.

On 2026, which was kept aside until the end:

- **The model divides the error of the naive baseline by 3.6**: 941 MW against 3,375 MW.
- **It beats RTE's forecast as published** (1,316 MW), **but this is not a real win.** That forecast sits about 1 GW below consolidated demand. Once this offset is removed, RTE's error is 769 MW, lower than the model's.
- **On real-time data (November and December), RTE wins without any correction**: 887 MW against 1,242 MW.

The fair conclusion: a simple model gets close to RTE, and does not beat it.

## What was built

| File | Role |
|---|---|
| `src/elec_fr/features.py` | The features, built by one function for the backtest and the daily run |
| `src/elec_fr/model.py` | The model, and the two others it was compared with |
| `src/elec_fr/backtest.py` | Rolling backtest and scores |
| `src/elec_fr/forecast.py` | Tomorrow's forecast, with its checks |
| `src/elec_fr/publish.py` | Files for the dashboard |
| `tests/unit/test_{features,backtest,forecast,publish}.py` | 37 tests |

```powershell
$env:GCP_PROJECT_ID = "elec-fr-platform"
python -m elec_fr compare               # candidate models on 2025
python -m elec_fr backtest --year 2026  # replay a year
python -m elec_fr forecast              # forecast tomorrow
```

## The rule: what is known, and when

On day D, the model forecasts every hour of day D+1. **The cutoff is 00:00 in Paris on day D.** The last demand it may use is that of day D-1.

```
   D-1               D                 D+1
|------------|-----------------|-----------------|
 last demand ^ cutoff   ^ run    hours forecast
   used        00:00      09:17
```

Why midnight, when the run is at 09:17 (16:17 until 30 December):

- **Same result at any time.** A late run, a retry or a run by hand on day D uses the same data.
- **Fair to RTE.** RTE's forecast appears during day D, at a time we do not know: it was absent at 01:42 and present at 20:00. With this cutoff, the model never sees more recent demand than RTE could.
- **Simple.** Every hour uses the same lags. With a cutoff at noon, morning and evening hours would need different ones.

The price was measured on 2025 with a prototype: 1,003 MW with midnight, 887 MW with noon. Using the morning's demand would remove about 12% of the error. This is the first improvement to consider.

The temperature is a forecast issued about two days before each hour, so it respects the cutoff too.

## Features

29 features, for each hour:

| Group | Features | Why |
|---|---|---|
| Demand at the same hour | 2, 7, 9 and 14 days before | Recent level, weekly rhythm, and the change over the week |
| Average demand of a day | 2 and 9 days before | Level of the whole country |
| Temperature of the hour | Temperature, degrees below 16 °C (heating), degrees above 20 °C (cooling) | Demand rises on both sides, so a straight line on temperature is not enough |
| Temperature behind the lags | Heating 2 and 7 days before, cooling 7 days before | Lets the model correct last week's demand if it was colder |
| Heating need of a day | Target day, 1, 2 and 7 days before | Buildings cool slowly |
| Calendar | Day of the week, holidays on the target day and 1, 2 and 7 days before, Christmas period | A holiday also distorts the lags of the days after it |

A single missing hour, such as the one that does not exist in spring, takes the value of the hour before. It never takes the one after, which could be beyond the cutoff.

## Model

**A ridge regression per hour of the day.** It is a linear regression with a penalty on large coefficients. Demand two and seven days ago are very similar, and the penalty keeps their coefficients stable. One model per hour lets 03:00 and 19:00 react differently to cold.

Compared on 2025 only, with a new training every month:

| Candidate | MAE | MAPE |
|---|---|---|
| **One ridge per hour** | **1,000 MW** | **1.98%** |
| Boosted trees (`HistGradientBoostingRegressor`) | 1,641 MW | 3.07% |
| Ridge without the weather | 1,808 MW | 3.41% |

- **Trees lose** here. There is little history (11 months at the start of 2025), and trees cannot predict beyond the values they have seen. They were used with default settings, so tuning could reduce the gap.
- **The weather** removes 45% of the error.
- The penalty stays at scikit-learn's default (1.0). Values from 0.1 to 3 gave 995 to 1,019 MW on 2025. Adding yearly sine curves did not help either.

## Validation

For each day, the backtest trains the model on the days before the cutoff, then forecasts the day. This is a new training every day, exactly like the daily run. A test checks that both give the same forecast.

Every forecast is scored on the same hours: those where demand, the model, the baseline and both versions of RTE exist.

### Results

| Forecast | 2025 MAE | 2025 MAPE | 2026 MAE | 2026 MAPE | 2026 bias |
|---|---|---|---|---|---|
| **Model** | **977 MW** | **1.93%** | **941 MW** | **1.84%** | -75 MW |
| Same hour last week | 3,449 MW | 6.41% | 3,375 MW | 6.38% | +206 MW |
| RTE, as published | 1,303 MW | 2.63% | 1,316 MW | 2.61% | -935 MW |
| RTE, offset removed | 842 MW | 1.66% | 769 MW | 1.50% | +52 MW |

8,759 hours in 2025. 8,685 hours in 2026, to 28 December. The choices were made on 2025, so only 2026 is a true test.

![Monthly error in 2026](../images/backtest-2026.svg)

### The offset in RTE's forecast

A trained model corrects a constant offset by itself, and RTE's raw forecast does not. To compare the skill of both, "offset removed" subtracts RTE's average error at the same hour over 28 past days, all before the cutoff. The 28 days were not tuned.

| 2026 | Hours | Model MAE | RTE MAE | RTE offset removed | RTE bias |
|---|---|---|---|---|---|
| Consolidated data, January to October | 7,293 | 884 MW | 1,398 MW | 740 MW | -1,153 MW |
| Real-time data, November and December | 1,392 | 1,242 MW | 887 MW | 919 MW | +204 MW |

The offset is there in November and December 2025, now consolidated (about -1,050 MW), and not in the same months of 2026, still in real time. This suggests that consolidation raises the demand figure, and that RTE forecasts something closer to the real-time one. We have no copy of the same month before and after consolidation, so it is not proven. The archive will show it in a few months, because Git keeps the old versions.

### By month, 2026 (MAE in MW)

| Month | Model | Baseline | RTE | RTE offset removed |
|---|---|---|---|---|
| January | 1,327 | 6,783 | 1,286 | 1,034 |
| February | 976 | 4,947 | 1,455 | 899 |
| March | 890 | 3,595 | 1,577 | 840 |
| April | 713 | 4,433 | 1,632 | 664 |
| May | 873 | 2,267 | 1,750 | 641 |
| June | 896 | 2,569 | 1,695 | 765 |
| July | 872 | 2,419 | 1,429 | 657 |
| August | 1,010 | 1,515 | 1,277 | 646 |
| September | 523 | 911 | 1,000 | 613 |
| October | 753 | 2,107 | 891 | 656 |
| November | 1,120 | 4,934 | 746 | 830 |
| December, to the 28th | 1,373 | 4,243 | 1,038 | 1,014 |

### By type of day, 2026 (MAE in MW)

| Days | Hours | Model | Baseline | RTE | RTE offset removed |
|---|---|---|---|---|---|
| Public holidays | 263 | 1,371 | 6,085 | 1,532 | 1,057 |
| Cold days, below 5 °C on average | 478 | 1,774 | 7,091 | 1,545 | 1,246 |

Cold days are the weak point: the model is 905 MW too low on average.

By hour, the model's error goes from 769 MW at 04:00 to 1,081 MW at 08:00. All hours are in [`2026-scores.csv`](https://github.com/Ghaith-Saidani/elec-fr-platform/blob/data/dashboard/backtest/2026-scores.csv).

## What differs between the backtest and real life

| | Backtest | Daily run | Effect |
|---|---|---|---|
| Recent demand | Consolidated until October 2026 | Real-time for the last weeks | November and December show the real conditions: 1,242 MW. In the same months of 2025, on consolidated data, the error was close (1,373 and 1,234 MW), so winter explains more of it than the data type |
| History used for training | Today's corrected version | The version of the day | Not measured |
| RTE's forecast | The final one in the source | The one visible during the run | RTE may use the weather and the demand of day D, which the model does not. This is an advantage for RTE |

**The live error to expect in winter is therefore closer to 1,250 MW than to 941 MW.**

## Leakage tests

- **Changing everything after the cutoff changes nothing.** Demand, baseline and RTE are replaced by absurd values, on ordinary and clock-change days. Features and forecasts stay identical.
- **The test can fail.** Another test changes the last day before the cutoff and checks that the features move.
- **Same on real data.** For 11 days, including four clock changes and three holidays, everything after the cutoff was removed and the daily code was run. The largest difference with the backtest was 0.5 MW, which is rounding.

## Independent check

A script without pandas or project code read the raw Parquet archive and recomputed demand, baseline, RTE, the RTE correction, MAE, MAPE and bias. Every published column was equal within 0.05 MW (rounding), and all scores matched.

## Daily run

`forecast` runs after the dbt tests and before publishing. It reads the marts, trains, forecasts, and writes the dashboard files.

- **A stored forecast is never rewritten.** The first one of the day counts. A second run logs "already stored" and only refreshes the other files.
- **No past forecast is filled in.** If a day is missed, it stays missing. Only the backtest covers the past, in its own folder.
- **It stops rather than guess.** The task fails if an hour or a temperature is missing, if the last hour before the cutoff has no demand, if there is less than a year to train on, or if a value is outside 25 to 105 GW. RTE's forecast is not an input, so it may be missing.

### Published files

In `dashboard/`, on the [`data` branch](https://github.com/Ghaith-Saidani/elec-fr-platform/tree/data). Columns are described in its README.

| File | Size | Written |
|---|---|---|
| `forecast/YYYY-MM.csv` | 2.4 kB a day | A day is added at the end |
| `backtest/YYYY.parquet` | 320 kB a year | By hand |
| `backtest/YYYY-scores.csv` | 7 kB a year | By hand |
| `demand/YYYY-MM.parquet` | 19 kB a month, 680 kB in total | Changed months only |
| `generation/YYYY-MM.parquet` | 6 kB a month, 228 kB in total | Changed months only |
| `status.json` | 97 bytes | Every run |

An ordinary day therefore adds about 30 to 100 kB of files before Git's compression, mostly the current month of demand and the forecast file.

### Durations

| Command | Local time |
|---|---|
| `forecast` | 20 s |
| `compare` | 27 s |
| `backtest`, one year | 39 to 44 s |

### Results on GitHub Actions

Both runs were started by hand on 29 December 2026, after the merge.

| | [First run](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/runs/52427259189) | [Second run](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/runs/52427702317) |
|---|---|---|
| `forecast` task | 7 s, 24 hours stored for 30 December | 7 s, "already stored, first version kept" |
| Forecast file | Created | Identical, byte for byte |
| Whole DAG | 103 s | 100 s |
| Whole job, with the installation | 2 min 56 s | 2 min 32 s |

- The forecast was made at 02:45 in Paris, and all 24 values are equal to those of a run on another computer ten minutes earlier.
- RTE's forecast for 30 December was not published yet, so its column is empty for that day.
- The dashboard files were read back from GitHub without a login.

## Technology choices

| Choice | Why | Alternatives |
|---|---|---|
| **scikit-learn** | Standard, and the whole model fits in a few lines | statsmodels: more statistics, less common in pipelines. Prophet or a neural network: harder to explain, and not needed here |
| **Ridge** | Trains in milliseconds, can be explained coefficient by coefficient, and won on 2025 | Boosted trees, compared above |
| **pandas** | Shifting a table by day and hour is one call | The same lags in SQL: possible, but the backtest would need a second version |
| **CSV for live forecasts** | A line can be added without touching the others, and GitHub shows it | Parquet must be written again as a whole |
| **Files on the `data` branch** | Free, public, and the dashboard needs no Google login | A BigQuery table: expires after 60 days and needs credentials |

No model file is stored: one training takes less than a tenth of a second, so the model is made again every day.

## Problems and solutions

| Problem | Solution |
|---|---|
| The model seemed to beat RTE by 28%, which was suspicious | Looking at the bias showed the 1 GW offset. A corrected version of RTE and a split by data type were added |
| Windows Smart App Control blocked scikit-learn 1.10.0 on this computer | Version 1.8.0 loads normally, and is pinned. The protection was not touched |
| A missing hour filled with an average of its neighbours could take a value from after the cutoff | Use the hour before only. A test covers the last hour before the cutoff |
| The candidate "without weather" still contained the raw temperature | Fixed before the comparison above |
| Averages computed again differ by tiny amounts, which would rewrite old files | Round to 0.1 MW before comparing. The second run on GitHub showed that values exactly halfway, such as 69,759.75, still changed side. The noise is now removed first, and a test covers it |

## Known limits

- **Two years of history are short.** The model has seen few cold spells and only two or three of each holiday.
- **The twelve days around New Year have one yes/no feature.** This is crude.
- **Days between a holiday and a weekend are only half covered.** The model knows if yesterday was a holiday, not if tomorrow is.
- **No uncertainty range.** The forecast is a single number per hour.
- **One day of the source missing means one day without forecast**, and the archive is not published that day either. The next run catches up on the archive.
- **When RTE's forecast for tomorrow appears is still unknown.** Each live forecast now stores what was visible, so the answer will come with the scheduled runs.
- **The live record is only starting.** Its scores will mean something after a few weeks.
