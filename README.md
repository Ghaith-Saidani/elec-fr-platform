# elec-fr-platform

Daily French electricity data platform: ingestion, modelling, next-day demand forecast and dashboard.

**Status:** phase 0 of 6 (foundations). See the [plan and design decisions](docs/plan.md).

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

## Data sources

- éco2mix, RTE via [ODRÉ](https://odre.opendatasoft.com/), Licence Ouverte 2.0
- [Open-Meteo](https://open-meteo.com/), CC BY 4.0
