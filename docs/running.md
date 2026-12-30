# Setup guide

Commands are for Windows PowerShell. On Linux or macOS, use `python3.12 -m venv` instead of `py -3.12 -m venv`, `bin` instead of `Scripts`, and `export NAME=value` instead of `$env:NAME = "value"`.

| To run | You need |
|---|---|
| The dashboard | Python 3.12 |
| The tests | Python 3.12 |
| The pipeline | Also Terraform, the gcloud CLI and a Google Cloud project **without a billing account** |
| Airflow with its interface | Also Docker |

## Dashboard

It reads the public files of the [`data` branch](https://github.com/Ghaith-Saidani/elec-fr-platform/tree/data), so it needs no login. It has its own small environment:

```powershell
py -3.12 -m venv .dashboard-venv
.dashboard-venv\Scripts\pip install -r dashboard\requirements.txt pytest==9.2.0
.dashboard-venv\Scripts\streamlit run dashboard\app.py
.dashboard-venv\Scripts\python -m pytest tests\dashboard
```

## Tests

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,dbt]"
ruff check .
ruff format --check .
sqlfluff lint dbt/models dbt/tests dbt/analyses
pytest -m "not sandbox"
```

If Windows blocks `sqlfluff.exe`, run `python -m sqlfluff` instead. The DAG tests need Airflow, which does not run on Windows: they run in CI.

## Google Cloud (0 €)

```powershell
gcloud auth application-default login
Copy-Item infra\terraform.tfvars.example infra\terraform.tfvars  # then set project_id
terraform -chdir=infra init
terraform -chdir=infra apply
```

In your own fork, also set `github_repository` in `terraform.tfvars`, and replace the project, the provider and the service account in `.github/workflows/`. The dashboard reads the address in `BASE_URL`, in `dashboard/feed.py`.

Then test the sandbox limits that the design relies on:

```powershell
$env:GCP_PROJECT_ID = "your-project-id"
pytest -m sandbox -n 4
```

## Ingestion

The archive lives on the `data` branch. Check it out into `data/`, which Git ignores on code branches:

```powershell
git fetch origin data
git worktree add data data
```

On a new project, create the BigQuery tables from this archive first:

```powershell
$env:GCP_PROJECT_ID = "your-project-id"
python -m elec_fr renew
```

Other commands:

```powershell
# Every day: recent months, plus éco2mix months RTE has not declared final
python -m elec_fr daily --load

# Download a range of months into the archive
python -m elec_fr backfill --start 2024-01 --end 2024-12

# Load archived months into BigQuery
python -m elec_fr load --start 2024-01 --end 2024-12
```

`renew` does nothing when the tables are complete and expire in more than 15 days.

| Table | One row per | Main columns |
|---|---|---|
| `raw.eco2mix` | quarter-hour | demand, RTE forecasts, generation by source, CO2 rate |
| `raw.open_meteo` | city and hour | temperature forecast two days ahead, latest temperature |

## dbt

```powershell
cd dbt
dbt deps
dbt source freshness
dbt build
dbt show --select benchmark_scores
cd ..
```

| Table | One row per | Content |
|---|---|---|
| `marts.fct_demand_hourly` | hour | demand, naive baseline, RTE forecast, temperature forecast, French calendar |
| `marts.fct_generation_daily` | complete day | average power by source, exchanges, CO2 rate |

## Forecast

```powershell
python -m elec_fr forecast              # forecast tomorrow and update the dashboard files
python -m elec_fr backtest --year 2026  # replay a year, with a new training every day
python -m elec_fr compare               # compare the candidate models on 2025
```

`forecast` and `backtest` write into `data/dashboard`. Live forecasts are stored with the time they were made and never rewritten. The backtest is in a separate folder.

## Orchestration

One Airflow DAG runs the whole pipeline every day at 09:17, Paris time:

```mermaid
flowchart LR
    A[renew_raw] --> B[ingest] --> C[check_freshness] --> D[build_models] --> E[forecast] --> F[publish_archive]
```

There is no permanent Airflow server. GitHub Actions installs Airflow, executes the DAG with `airflow dags test`, and stops. If a task still fails after two retries, the workflow fails.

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

In the interface, switching the DAG on starts the latest scheduled run. On Linux or macOS, first set `GOOGLE_LOGIN` to the path of `application_default_credentials.json`.

This picture was taken before the forecast task was added:

![The DAG in Airflow, with every task successful](images/airflow-dag.jpg)
