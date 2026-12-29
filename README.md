# elec-fr-platform

Daily French electricity data platform: ingestion, modelling, next-day demand forecast and dashboard.

[![Daily pipeline](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/daily.yml/badge.svg)](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/workflows/daily.yml)

![The dashboard: forecast for tomorrow](docs/images/dashboard.jpg)

**Status:** phase 5 of 6 (dashboard). The dashboard runs locally; its public deployment is pending. See the [plan and design decisions](docs/plan.md) and the [dbt documentation site](https://ghaith-saidani.github.io/elec-fr-platform/).

**Reports**, with what was built, why, and the measured results:

- [Phase 0, foundations](docs/reports/phase-0-foundations.md)
- [Phase 1, ingestion](docs/reports/phase-1-ingestion.md)
- [Phase 2, dbt models](docs/reports/phase-2-dbt.md)
- [Phase 3, orchestration](docs/reports/phase-3-orchestration.md)
- [Phase 4, demand forecast](docs/reports/phase-4-forecast.md)
- [Phase 5, dashboard](docs/reports/phase-5-dashboard.md)

## Development

Requires Python 3.12. On Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,dbt]"
ruff check .
sqlfluff lint dbt/models dbt/tests dbt/analyses
pytest -m "not sandbox"
```

## Google Cloud (0 €)

Requires Terraform, the gcloud CLI and a project **without a billing account**.

```powershell
gcloud auth application-default login
Copy-Item infra\terraform.tfvars.example infra\terraform.tfvars  # then set project_id
terraform -chdir=infra init
terraform -chdir=infra apply
```

Then test the sandbox assumptions the design relies on:

```powershell
$env:GCP_PROJECT_ID = "your-project-id"
pytest -m sandbox -n 4
```

## Ingestion

Each source is downloaded one UTC month at a time, validated, written to a Parquet archive and loaded into BigQuery `raw`. A month that did not change is neither rewritten nor reloaded, and an empty or partial response never replaces good data.

The archive lives on the [`data` branch](https://github.com/Ghaith-Saidani/elec-fr-platform/tree/data). Check it out into `data/` (ignored by Git on code branches):

```powershell
git fetch origin data
git worktree add data data
```

Then:

```powershell
$env:GCP_PROJECT_ID = "your-project-id"

# Every day: recent months, plus éco2mix months RTE has not declared final
python -m elec_fr daily --load

# Download a range of months into the archive
python -m elec_fr backfill --start 2024-01 --end 2024-12

# Load archived months into BigQuery
python -m elec_fr load --start 2024-01 --end 2024-12

# Recreate the tables from the whole archive, only if one is incomplete or expires within 15 days
python -m elec_fr renew
```

| Table | One row per | Main columns |
|---|---|---|
| `raw.eco2mix` | quarter-hour | demand, RTE forecasts, generation by source, CO2 rate |
| `raw.open_meteo` | city and hour | temperature forecast two days ahead, latest temperature |

## Models

dbt turns `raw` into two tables. Run it from the `dbt` folder, after an ingestion:

```powershell
$env:GCP_PROJECT_ID = "your-project-id"
cd dbt
dbt deps
dbt source freshness
dbt build
dbt show --select benchmark_scores
```

| Table | One row per | Content |
|---|---|---|
| `marts.fct_demand_hourly` | hour | demand, naive baseline, RTE forecast, temperature forecast, French calendar |
| `marts.fct_generation_daily` | complete day | average power by source, exchanges, CO2 rate |

## Forecast

Every day, a ridge regression forecasts each hour of tomorrow. It uses demand up to yesterday evening, a temperature forecast issued about two days ahead, and the calendar.

```powershell
python -m elec_fr forecast              # forecast tomorrow and update the dashboard files
python -m elec_fr backtest --year 2026  # replay a year, with a new training every day
python -m elec_fr compare               # compare the candidate models on 2025
```

Average error per hour. The model was chosen on 2025, and 2026 was kept for the final test:

| Forecast | 2025 | 2026, to 28 December |
|---|---|---|
| **Model** | **977 MW (1.93%)** | **941 MW (1.84%)** |
| Same hour last week | 3,449 MW (6.41%) | 3,375 MW (6.38%) |
| RTE day-ahead forecast, as published | 1,303 MW (2.63%) | 1,316 MW (2.61%) |
| RTE day-ahead forecast, usual offset removed | 842 MW (1.66%) | 769 MW (1.50%) |

**The model does not really beat RTE.** RTE's forecast is about 1 GW lower than consolidated demand, and removing this offset puts RTE ahead. On the real-time data of November and December 2026, RTE wins without any correction: 887 MW against 1,242 MW. [Details](docs/reports/phase-4-forecast.md).

Live forecasts are stored with the time they were made and never rewritten. They are on the [`data` branch](https://github.com/Ghaith-Saidani/elec-fr-platform/tree/data), with the backtest in a separate folder.

## Dashboard

A Streamlit page in French and English: tomorrow's forecast, its results compared with RTE, and the generation mix. It reads the public files of the `data` branch, so it needs no Google login. It has its own small environment:

```powershell
py -3.12 -m venv .dashboard-venv
.dashboard-venv\Scripts\pip install -r dashboard\requirements.txt
.dashboard-venv\Scripts\streamlit run dashboard\app.py
```

## Orchestration

One Airflow DAG runs the whole pipeline every day at 16:17, Paris time:

```mermaid
flowchart LR
    A[renew_raw] --> B[ingest] --> C[check_freshness] --> D[build_models] --> F[forecast] --> E[publish_archive]
```

There is no permanent Airflow server, because no free host is dependable enough. GitHub Actions installs Airflow, executes the DAG with `airflow dags test`, and stops. If a task still fails after two retries, the workflow fails.

```powershell
gh workflow run daily.yml                          # run it now
gh run list --workflow daily.yml --event schedule  # check the scheduled runs
gh workflow enable daily.yml                       # if GitHub switched it off (60 days without activity)
```

The same DAG runs with the full Airflow interface in Docker, using the Google login of this computer. It writes to BigQuery and to `data/`, but never pushes to GitHub.

```powershell
$env:GCP_PROJECT_ID = "your-project-id"
docker compose up --build   # then http://localhost:8080
docker compose down
```

In the interface, switching the DAG on starts the latest scheduled run.

This picture was taken before the forecast task was added.

![The DAG in Airflow, with every task successful](docs/images/airflow-dag.jpg)

## Data sources

- éco2mix, RTE via [ODRÉ](https://odre.opendatasoft.com/), Licence Ouverte 2.0
- [Open-Meteo](https://open-meteo.com/), CC BY 4.0
