# Plan

Each phase was built on its own branch. Small fixes and reports sometimes came in a second pull request.

| Phase | Content | Done when |
|---|---|---|
| 0. Foundations | CI, Terraform, sandbox tests | CI is green and the sandbox assumptions are tested |
| 1. Ingestion | API clients, retries, logging, backfill from 2024 | Loading a month twice gives identical data |
| 2. dbt | Staging, intermediate, marts, tests, freshness, docs | Tests pass, including on clock-change days |
| 3. Orchestration | Airflow in Docker, daily GitHub Actions run | Three scheduled runs in a row succeed |
| 4. Forecast | Baseline, model, time-based validation | A rolling 2026 backtest compares model, baseline and RTE |
| 5. Dashboard | Streamlit app | The public link works |
| 6. README | English and French, results, limits, cost | Every published number can be reproduced |

## Status on 31 December 2026

| Phase | Status |
|---|---|
| [0. Foundations](reports/phase-0-foundations.md) | Done |
| [1. Ingestion](reports/phase-1-ingestion.md) | Done |
| [2. dbt](reports/phase-2-dbt.md) | Done |
| [3. Orchestration](reports/phase-3-orchestration.md) | **Built, not proven yet.** The first scheduled run succeeded, the second failed on 31 December at 00:39. The bug is fixed and the run moved to 09:17, so the count of three in a row starts again |
| [4. Forecast](reports/phase-4-forecast.md) | Done. The model beats the baseline, and does not really beat RTE. The first live day, 30 December, had an error of 936 MW, against 854 MW for RTE and 4,241 MW for the baseline. One day proves nothing yet |
| [5. Dashboard](reports/phase-5-dashboard.md) | Done. The [public link](https://elec-fr-platform.streamlit.app) works without a login |
| [6. README](reports/phase-6-readme.md) | Done. Numbers were recomputed or traced to a report |

To check the scheduled runs, run `gh run list --workflow daily.yml --event schedule --limit 3`: the three lines must say `success`.

## Limits checked on 28 December 2026

| Service | Limit | Consequence |
|---|---|---|
| [BigQuery sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox) | 10 GiB of storage for life, not refunded on deletion | Keep daily writes small |
| BigQuery sandbox | 1 TiB of queries a month | Not a concern at this size |
| BigQuery sandbox | Tables and partitions expire after 60 days | Permanent history is kept as Parquet on GitHub |
| BigQuery sandbox | No DML, no streaming | Replace whole months instead of using `MERGE` |
| éco2mix (ODRÉ) | 50,000 calls a month per dataset | Not a concern |
| [Open-Meteo](https://open-meteo.com/en/terms) | 10,000 calls a day, 300,000 a month, non-commercial | Attribution required |
| [GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) | Cron stops after 60 days without repository activity | If it stops, enable it again: the next run fills the gap |
| [Streamlit Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app) | Sleeps after 12 hours without traffic | Screenshot in the README |

## Decisions

- **Integer month partitions.** Date partitions older than 60 days would be deleted on load.
- **Airflow without a server.** Full UI in local Docker; the daily run executes the same DAG on GitHub Actions.
- **Local Terraform state.** A Cloud Storage backend would need billing.
- **Archived weather forecasts for training.** Observed temperatures would leak the future into the model.
- **RTE's day-ahead forecast as a second benchmark**, next to the naive baseline.
- **Keyless login.** GitHub Actions gets a short-lived Google token (Workload Identity Federation), so no key is stored.
- **The archive is the reference, BigQuery is a copy.** Reloading a month does not extend a table's 60-day life, so the daily run recreates the tables from the archive when they have less than 15 days left.
- **Refresh since the last run.** The daily run starts from the last archived month, so a long stop leaves no hole.
- **Publish last.** The archive is pushed only after the dbt tests pass and the forecast is made. A failed run is simply done again from the previous archive.
- **Two environments.** Airflow and dbt need different versions of the same libraries, so the DAG calls the project through its own virtual environment.
- **Refresh until final.** The daily run downloads again every éco2mix month that RTE has not declared final, so late corrections are picked up without a fixed look-back.
- **Eight cities stand for all regions.** Each city is weighted by the population of the regions around it, not by its own.
- **Demand is the average of :00 and :30**, in history and in real time, and null if one is missing.
- **The baseline follows the clock.** It is the same local time seven days earlier. When 02:00 was repeated or skipped a week before, it uses 01:00 UTC in autumn and 00:00 UTC in spring.
- **Observed temperature stops at `raw`.** No dbt model selects it, and a test checks this.
- **Only the marts are tables.** Views write nothing. A full build writes 2.48 MB; a year of daily runs and CI is estimated at 15% of the lifetime quota.
- **Weather stops at tomorrow.** Beyond that, the "two days ahead" forecast does not exist yet and the API returns the latest one instead.
- **The forecast stops at midnight.** For day D+1, no demand after 00:00 on day D is used. Every run of the day gives the same result, and the model never knows more than RTE.
- **One ridge regression per hour**, trained again every day. It beat boosted trees on 2025, and it can be explained.
- **Two versions of RTE's forecast**: as published, and with its usual offset removed. The second one is the fair opponent.
- **The first forecast of a day is final.** Later runs never rewrite it, and missed days are not filled in.
- **The dashboard reads files, not BigQuery.** They are in `dashboard/` on the `data` branch, so the public app needs no Google login.
- **The dashboard has its own requirements.** The public app does not install Airflow, dbt or BigQuery.
- **Live forecasts and the backtest never share a chart.** Each section says which one it shows.
- **Paris time is written by Python**, never converted by the browser, so clock changes and foreign visitors see the right hours.

## Data facts found in phase 4

- RTE's published day-ahead forecast is about 1 GW lower than consolidated demand on average, but not lower than real-time demand.

## Data facts found in phase 1

- On spring clock-change days, éco2mix publishes the local hour that does not exist, with the same UTC times as the next one. The real hour is kept.
- On autumn clock-change days, the repeated hour is published once: 00:00-00:45 UTC is missing. The gap is kept in `raw`, and dbt must handle it.
- Consolidated data has demand only every half-hour; real-time data has it every quarter-hour.
- Forecast temperatures start on 20 January 2024 at 12:00 UTC.

## Tested on the real sandbox (29 December 2026)

`tests/sandbox` runs in CI and confirms that:

- reloading a month twice gives the same result, and months from 2024 are kept;
- rows from 2024 in a date-partitioned table are lost;
- `DELETE` is rejected because billing is off;
- tables expire within 60 days.
