# elec-fr-platform

**English** · [Français](README.fr.md)

A data platform that forecasts French electricity demand for the next day. Every day, it collects public data, transforms it in BigQuery, forecasts each hour of tomorrow and publishes a live dashboard. It costs 0 €.

[![CI](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/ci.yml)
[![Daily pipeline](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/daily.yml/badge.svg)](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/daily.yml)

> **Live dashboard:** [elec-fr-platform.streamlit.app](https://elec-fr-platform.streamlit.app/?lang=en). After 12 hours without a visit it sleeps: click the button to wake it.

<img src="docs/images/dashboard.jpg" alt="The dashboard: tomorrow's demand forecast, with its peak, its average and the change from last week" width="620">

## How it works

```mermaid
flowchart TB
    S1[éco2mix, RTE<br>demand and generation] --> ING
    S2[Open-Meteo<br>temperature forecasts] --> ING
    subgraph DAG["Airflow DAG, run every day by GitHub Actions"]
        ING[Ingestion<br>Python] --> DBT[Models and tests<br>dbt] --> ML[Forecast<br>scikit-learn] --> PUB[Publication]
    end
    ING --> BQ[(BigQuery sandbox)]
    DBT <--> BQ
    BQ --> ML
    PUB --> GIT[(data branch on GitHub<br>Parquet and CSV)]
    GIT --> APP[Streamlit dashboard]
```

- **Ingestion.** Each month is downloaded, checked, then replaced as a whole, so a run can be repeated safely.
- **Transformation.** dbt builds an hourly demand table and a daily generation table, clock changes included.
- **Forecast.** One ridge regression per hour of the day, trained again every day. It only uses what was known at midnight, the day before the target day.
- **Publication.** Data reaches the public `data` branch only if every earlier step succeeded.

## Results

Average error of the hourly forecasts. The model was chosen on 2025; 2026 was kept for the final test.

| 1 January to 28 December 2026 | MAE | MAPE |
|---|---|---|
| Same hour last week (baseline) | 3,375 MW | 6.38% |
| RTE's day-ahead forecast, as published | 1,316 MW | 2.61% |
| **This model** | **941 MW** | **1.84%** |
| RTE's day-ahead forecast, usual offset removed | 769 MW | 1.50% |

**The model divides the baseline's error by 3.6, but it does not really beat RTE**, the French grid operator. RTE's published forecast is on average about 1 GW lower than consolidated demand, the corrected figure published later. Without this offset, RTE is ahead. On the real-time data of November and December, RTE is also ahead without any correction: 887 MW against 1,242 MW.

These figures come from a day-by-day replay of 2026. Live forecasts start with 30 December 2026. [Method and detailed results](docs/reports/phase-4-forecast.md).

## Technology choices

| Need | Choice | Why |
|---|---|---|
| Warehouse | BigQuery sandbox | A real cloud warehouse, free without a bank card |
| Transformation | dbt | SQL, tests and documentation in one place |
| Orchestration | Airflow, run by GitHub Actions | Task order, retries and time limits, without paying for a server |
| Permanent storage | Parquet on a Git branch | Free and public; BigQuery sandbox tables expire after 60 days |
| Forecast | Ridge regression (scikit-learn) | Can be explained, and beat boosted trees on 2025 |
| Dashboard | Streamlit | Python only; reads public files, so it needs no secret |
| Infrastructure | Terraform | Cloud resources are described in code; GitHub logs in without a stored key |

## Run it

The dashboard needs only Python 3.12 (PowerShell commands):

```powershell
git clone https://github.com/Ghaith-Saidani/elec-fr-platform.git
cd elec-fr-platform
py -3.12 -m venv .dashboard-venv
.dashboard-venv\Scripts\pip install -r dashboard\requirements.txt
.dashboard-venv\Scripts\streamlit run dashboard\app.py
```

To run the tests or the whole pipeline, with your own Google Cloud project, follow [the setup guide](docs/running.md).

## Tests and CI

Every pull request runs, in parallel:

- Python and SQL linting, and Terraform validation;
- 127 Python tests, on ingestion, forecast, dashboard and DAG. Some check that the model never sees the future;
- 34 dbt data tests and 7 dbt unit tests, clock changes included, on the last two months of real data;
- 4 tests of BigQuery's limits, on the real sandbox.

## Limits

- **Three scheduled runs in a row are not proven yet.** The first one succeeded on 29 December 2026. The second failed: GitHub started it 8 hours late, after midnight, which revealed a date bug. [What happened and the fix](docs/reports/phase-3-orchestration.md#incident-of-30-december-2026).
- **GitHub's scheduler gives no guarantee**: a run can start late or be skipped. The next run catches up on the data, but a missed forecast stays missing, like the one for 31 December 2026.
- **Cold days are the model's weak point.** Its error rises to 1,774 MW when the average temperature is below 5 °C.
- **Less than three years of history**, and a forecast without an uncertainty range.

## Cost: 0 €

No billing account is linked to the project. These are the free limits that shaped it:

| Service | Limit | Answer |
|---|---|---|
| BigQuery sandbox | 10 GiB of storage for life | One full dbt build writes 2.48 MB. All uses: about 15% of the quota a year (estimate) |
| BigQuery sandbox | Tables expire after 60 days | Rebuilt from the Parquet archive before the deadline |
| BigQuery sandbox | No `MERGE` or `DELETE` | Whole months are replaced |
| GitHub Actions | Schedule stops after 60 days without repository activity | Switched on again by hand |

## Read more

- [dbt documentation site](https://ghaith-saidani.github.io/elec-fr-platform/): tables, columns, tests and lineage
- [Plan, status and design decisions](docs/plan.md)
- [Setup guide](docs/running.md)
- Phase reports: [0, foundations](docs/reports/phase-0-foundations.md) · [1, ingestion](docs/reports/phase-1-ingestion.md) · [2, dbt](docs/reports/phase-2-dbt.md) · [3, orchestration](docs/reports/phase-3-orchestration.md) · [4, forecast](docs/reports/phase-4-forecast.md) · [5, dashboard](docs/reports/phase-5-dashboard.md) · [6, README and audit](docs/reports/phase-6-readme.md)

## Data and licences

- Electricity: éco2mix, RTE, published by [ODRÉ](https://odre.opendatasoft.com/), [Licence Ouverte 2.0](https://www.data.gouv.fr/pages/legal/licences/etalab-2-0).
- Weather data by [Open-Meteo.com](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its free API is for non-commercial use.
- The data is transformed: hourly and daily averages, and a national temperature.
- Code: [MIT](LICENSE).
