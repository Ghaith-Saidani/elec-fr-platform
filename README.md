# elec-fr-platform

Daily French electricity data platform: ingestion, modelling, next-day demand forecast and dashboard.

**Status:** phase 1 of 6 (ingestion). See the [plan and design decisions](docs/plan.md).

**Reports**, with what was built, why, and the measured results:

- [Phase 0, foundations](docs/reports/phase-0-foundations.md)
- [Phase 1, ingestion](docs/reports/phase-1-ingestion.md)

## Development

Requires Python 3.12. On Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
ruff check .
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

# At least every 60 days: recreate the tables from the whole archive
python -m elec_fr load --rebuild
```

| Table | One row per | Main columns |
|---|---|---|
| `raw.eco2mix` | quarter-hour | demand, RTE forecasts, generation by source, CO2 rate |
| `raw.open_meteo` | city and hour | temperature forecast two days ahead, latest temperature |

## Data sources

- éco2mix, RTE via [ODRÉ](https://odre.opendatasoft.com/), Licence Ouverte 2.0
- [Open-Meteo](https://open-meteo.com/), CC BY 4.0
