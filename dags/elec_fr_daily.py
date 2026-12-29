"""Daily pipeline. The work itself is in the `elec_fr` package and in dbt.

The same DAG runs in two places: in the local Docker UI, and every day on
GitHub Actions with `airflow dags test`.
"""

import os
from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

# The project has its own virtual environment: Airflow and dbt need different
# versions of the same libraries.
PROJECT = os.environ.get("ELEC_FR_HOME", "/opt/elec-fr")
BIN = os.environ.get("ELEC_FR_BIN", f"{PROJECT}/.venv/bin")


def task(task_id: str, command: str, minutes: int, folder: str = "") -> BashOperator:
    return BashOperator(
        task_id=task_id,
        bash_command=f"{command} ",  # Airflow reads a command ending in .sh as a template file
        cwd=f"{PROJECT}/{folder}",
        append_env=True,
        execution_timeout=timedelta(minutes=minutes),
    )


with DAG(
    dag_id="elec_fr_daily",
    description="Ingest, transform, forecast and publish French electricity data",
    schedule="17 16 * * *",
    start_date=pendulum.datetime(2026, 12, 1, tz="Europe/Paris"),
    catchup=False,  # one run refreshes everything that is not final, so old runs are useless
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=1)},
    doc_md=__doc__,
) as dag:
    # First, because ingesting into a missing table would create it with recent months only.
    renew_raw = task("renew_raw", f"{BIN}/python -m elec_fr renew", 15)
    ingest = task("ingest", f"{BIN}/python -m elec_fr daily --load", 15)
    check_freshness = task(
        "check_freshness", f"{BIN}/dbt deps && {BIN}/dbt source freshness", 5, "dbt"
    )
    build_models = task("build_models", f"{BIN}/dbt build", 15, "dbt")
    # Reads the marts, and writes tomorrow's forecast and the dashboard files to the archive.
    forecast = task("forecast", f"{BIN}/python -m elec_fr forecast", 5)
    publish_archive = task("publish_archive", "bash scripts/publish_archive.sh", 5)

    renew_raw >> ingest >> check_freshness >> build_models >> forecast >> publish_archive
