# Phase 2 report: dbt models

29 December 2026. Code: [pull request 5](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/5). Documentation site: [dbt docs](https://ghaith-saidani.github.io/elec-fr-platform/).

## Summary

dbt turns the raw data into two tables: hourly demand for the forecast, and the daily energy mix for the dashboard. Clock changes, missing values and the risk of leaking the future are handled in one place each, and tested. The hourly table was recomputed from the Parquet archive with separate Python code, and every value matched.

## What was built

```mermaid
flowchart LR
    R1[(raw.eco2mix)] --> S1[stg_eco2mix__quarter_hours]
    R2[(raw.open_meteo)] --> S2[stg_open_meteo__city_hours]
    S1 --> D[int_demand_hourly]
    S2 --> T[int_temperature_hourly]
    W[/city_weights/] --> T
    D --> H[int_hours]
    T --> H
    P[/french_public_holidays/] --> H
    H --> F[fct_demand_hourly]
    D --> F
    T --> F
    S1 --> G[fct_generation_daily]
```

| Model | One row per | Rows | Type |
|---|---|---|---|
| `stg_eco2mix__quarter_hours` | quarter-hour | 105,008 | view |
| `stg_open_meteo__city_hours` | city and hour | 210,048 | view |
| `int_demand_hourly` | hour present in éco2mix | 26,252 | view |
| `int_temperature_hourly` | hour | 26,256 | view |
| `int_hours` | hour, without gaps, with the French calendar | 26,256 | view |
| `fct_demand_hourly` | hour, up to the end of tomorrow | 26,256 | table |
| `fct_generation_daily` | complete day in Paris | 1,093 | table |

Three small CSV files (dbt seeds) complete the sources: city weights, public holidays until 2031, and the gaps already known in the source.

## Technology choices

| Choice | Why | Alternatives |
|---|---|---|
| **dbt** | SQL with dependencies, tests and documentation in one place, and a standard tool in data teams | Plain SQL scripts leave the order and the tests to write by hand; Dataform is specific to Google Cloud |
| **dbt 1.12** | The version that was tested here, with the BigQuery adapter as a normal Python package | dbt v2 exists. Moving to it is a separate change |
| **`dbt_utils`** | Ready-made tests for ranges and combined keys. The version is locked | Writing them by hand: more code to maintain |
| **SQLFluff** | One consistent SQL style. It needs neither dbt nor a login here | No linting; its dbt mode is slower and needs a connection |
| **GitHub Pages** | Free for public repositories, updated by the same CI | A hosted catalogue: too much for seven models |

## Modelling choices

- **Three layers.** Staging renames and filters, intermediate aligns the time, marts are what other tools read.
- **Views, except for the marts.** A view writes nothing, and storage is the scarce resource here.
- **Half-hours only.** History has demand at :00 and :30. Real-time data also has :15 and :45, but using them would change the meaning of the average over time. An hour with a missing half is null.
- **UTC as the key.** `int_hours` generates every hour in UTC, then derives the time in Paris. The 25-hour and 23-hour days need no special case.
- **Baseline by clock time.** People follow the clock, so the baseline is the same local time seven days earlier, not 168 hours earlier.
- **No observed temperature.** Staging does not select it, so no later model can use it. A unit test in Python fails if any model names it.
- **Contracts on the marts.** The build fails if a column or a type changes, because the forecast and the dashboard depend on them.
- **Complete days only in the energy mix.** Comparing half of today with a whole day would be misleading. Autumn days have 25 hours but 24 published ones.

## Tests

| Type | Number | Examples |
|---|---|---|
| Data tests | 34 | Unique keys, accepted values, plausible ranges, generation equal to demand within 1,000 MW |
| dbt unit tests | 7 | Both clock-change days and the weeks after them, half-hour rule, weighted temperature, baseline |
| Python unit tests | 2 | Weights identical in dbt and Python, no observed temperature |
| Freshness | 2 | An error if the last daily run was missed |

**New gaps.** Past hours without demand are compared with the list of known gaps. One new gap is a warning, more than 24 stop the build.

**Freshness.** Both tables contain future hours, so the latest row is not a sign of fresh data. For éco2mix, only rows with demand count: warning after 6 hours, error after 24. The weather goes up to the end of tomorrow, so two days are taken off: about 15 hours after a normal run, 39 if one was missed, and an error after 36.

**In CI.** Every pull request runs `dbt parse` and SQLFluff. For branches of this repository, the whole project is also built on the last two months, in tables with a unique prefix. They are deleted at the end, even after a failure.

## Results

### Benchmarks

Average error per hour, on hours where demand, baseline and RTE's forecast all exist. Reproduce with `dbt show --select benchmark_scores`.

| Year | Hours | Baseline MAE | Baseline MAPE | RTE MAE | RTE MAPE |
|---|---|---|---|---|---|
| 2024 | 8,614 | 3,199 MW | 6.01% | 1,332 MW | 2.68% |
| 2025 | 8,759 | 3,449 MW | 6.41% | 1,303 MW | 2.63% |
| 2026, to 28 December | 8,686 | 3,375 MW | 6.38% | 1,316 MW | 2.61% |

RTE's error is about 2.6 times smaller than the baseline's, so the model of phase 4 has a serious opponent.

On half-hours, RTE's 2025 error is 1,324 MW and 2.67%. The hourly figure is lower on exactly the same data, because opposite errors in the two halves of an hour partly cancel out. Scores must therefore be compared at the same time step.

### Independent check

A Python script outside dbt read the Parquet archive and recomputed both marts.

| Check | Result |
|---|---|
| Demand, RTE forecast, baseline, temperature and calendar on 26,256 hours | 0 differences |
| 11 power columns on 1,093 days | 0 differences |
| Largest daily gap between demand and generation plus exchanges | 188 MW |
| Past hours without demand | 4, all known |
| Hours without a baseline after the first week | 1: 7 January 2026 at 23:00 UTC, a week after a missing value |

### Storage and time

| Measure | Value |
|---|---|
| Full build (51 steps) | 49 seconds |
| Written by one full build | 2.48 MB |
| Written by one CI build | 0.14 MB |

Estimate for one year, in the 10 GiB that the sandbox gives for life:

| Use | GB per year |
|---|---|
| Daily dbt build, with about 1 MB of growth over the year | 1.1 |
| Daily reload of the current month in `raw` | 0.2 |
| Monthly rebuild of `raw` | 0.24 |
| 300 CI builds | 0.04 |
| **Total** | **about 1.6, or 15% of the quota** |

A second full build gave the same tables. It also restarted the 60-day life of every table and view, unlike the loads of `raw`.

## Problems and solutions

| Problem | Solution |
|---|---|
| One week after the autumn change, 02:00 matches two hours, and BigQuery picks the one that the source does not publish. The baseline was empty once a year | Look up 03:00, which is never repeated, and go back one hour |
| One week after the spring change, 02:00 did not exist | The same rule gives 01:00, the hour just before |
| A city with no row at all would have changed the national temperature without any error | Count the cities, and return null if one is missing |
| The end of the calendar depended on the weather only, so late weather data would have hidden recent demand | Take the last hour of either source |
| The daily mix included the unfinished current day | Keep complete days only |

## Known limits

- **`raw` still expires on 26 February 2027** unless it is rebuilt. The staging and intermediate views read it directly, so they stop working with it.
- **Nothing is scheduled yet.** Builds are run by hand until phase 3.
- **CI depends on `raw`.** If those tables expire, the CI build fails too.
- **RTE's forecast for tomorrow may be missing** when the build runs. The column is then null.
- **The CO2 rate is a simple average** of the half-hours, not weighted by generation.
- **The storage estimate** counts the size of the tables written. Google does not show how much of the lifetime quota is used.
