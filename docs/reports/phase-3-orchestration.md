# Phase 3 report: orchestration

29 December 2026. Code: `phase-3-airflow` branch.

## Summary

One Airflow DAG now runs the whole pipeline: it renews the raw tables when needed, ingests, checks freshness, builds and tests the dbt models, then publishes the archive. GitHub Actions executes it every day at 16:17, Paris time. The same DAG runs in local Docker with the full Airflow interface.

## What was built

```mermaid
flowchart LR
    A[renew_raw] --> B[ingest] --> C[check_freshness] --> D[build_models] --> E[publish_archive]
    D -. phase 4 .-> F[forecast] -.-> E
```

| Task | What it does | If it fails |
|---|---|---|
| `renew_raw` | Recreates the raw tables from the archive if one is missing, incomplete, or expires within 15 days | Nothing is ingested into a missing table |
| `ingest` | Downloads the months since the last run and those that RTE has not declared final | Good data stays in place |
| `check_freshness` | Stops if the last demand value is more than 24 hours old | Yesterday's marts stay in place |
| `build_models` | Builds and tests the dbt project | The archive is not published |
| `publish_archive` | Commits the Parquet files to the `data` branch, only if they changed | The next run starts again from the previous archive |

Every task has two retries and a time limit, and two runs never overlap.

| File | Role |
|---|---|
| `dags/elec_fr_daily.py` | The DAG |
| `.github/workflows/daily.yml` | The daily run |
| `docker/Dockerfile`, `compose.yaml` | Local Airflow with its interface |
| `tests/dags/` | DAG tests, run by the CI job `dag` |

## Airflow without a server

Airflow normally runs all the time: a scheduler starts the tasks, a database keeps their history, and a web page shows them. That needs a machine that is always on, and no dependable free one was found.

Here, GitHub Actions starts a temporary machine every day, installs Airflow, and runs `airflow dags test elec_fr_daily`. This command executes the real DAG once, with its order, retries and time limits, and returns an error if the run fails.

| | On GitHub Actions | In local Docker |
|---|---|---|
| Who starts the run | GitHub's cron | Airflow's scheduler, or a click |
| Order, retries, time limits | Airflow | Airflow |
| History and logs | GitHub's run page | Airflow's interface, until the container is removed |
| Pushes the archive | Yes | No |

So the Airflow scheduler is not used in production, and there is no permanent Airflow history. `max_active_runs` and the DAG's own schedule only matter in Docker; on GitHub, the workflow's `concurrency` group and cron do that work. With a server, the same DAG file could be deployed after changing its paths and secrets.

## Technology choices

| Choice | Why | Alternatives |
|---|---|---|
| **Airflow 3.4.1** | The orchestrator most often asked for in data engineering | A plain list of workflow steps would be enough here, and simpler. It would have no retries per task and no way to rerun one task |
| **GitHub Actions as the host** | Free for public repositories, and already logged in to Google without a key | A small free virtual machine: needs a card or can be reclaimed. Managed Airflow is paid |
| **`BashOperator`** | Every task is a command that also works by hand | Python tasks would need the project and Airflow in the same environment |
| **Two virtual environments** | Airflow and dbt need different versions of the same libraries | A single one: every update could break the other tool |
| **Official constraints file** | Installs the exact versions that Airflow was tested with | Free versions can break an installation from one day to the next |
| **`airflow standalone` in Docker** | One container and one command | The official Compose file starts several services, which is too much for one DAG |

## Design choices

- **16:17, Paris time.** It is late enough to have most of the day's demand and early enough to forecast tomorrow. The minute is not round because GitHub delays jobs most at the start of an hour. The workflow uses GitHub's `timezone` option, so the time does not move with the clock changes.
- **One task after the other.** Each one needs the result of the previous one.
- **Publish last.** Only data that passed the dbt tests reaches the `data` branch. BigQuery is already up to date at that point, but this is safe: the next run compares with the old archive, and loads the same months again.
- **Safe to repeat.** Loads replace whole months, dbt rebuilds its tables, and an unchanged archive creates no commit.
- **The forecast has its place.** In phase 4, add one line, `forecast = task("forecast", ...)`, where the DAG has a comment, and put it between `build_models` and `publish_archive`.

## Local results

Measured on 29 December 2026 in Docker, with the Airflow scheduler and interface.

| Task | First run | Second run |
|---|---|---|
| `renew_raw` | 9 s | 2 s |
| `ingest` | 23 s, two files changed | 17 s, nothing changed |
| `check_freshness` | 10 s | 7 s |
| `build_models` | 50 s, 51 steps passed | 49 s, 51 steps passed |
| `publish_archive` | under 1 s, nothing pushed | under 1 s, nothing pushed |
| **Whole run** | **95 s** | **80 s** |

The latest demand value was 27 minutes old when it was ingested, far from the 6-hour warning.

Small test DAGs checked how `airflow dags test` behaves:

| Case | Result |
|---|---|
| A task that always fails | 3 attempts, next task not run, exit code 1 |
| A task that succeeds on the second attempt | The run succeeds, exit code 0 |

## Problems and solutions

| Problem | Solution |
|---|---|
| Airflow takes a command that ends in `.sh` for the name of a template file, so the publishing task would have failed every time | Add a space after the command. A test checks every task |
| After a stop of several weeks, the daily run only looked at the last ten days, so the months in between would have stayed empty for good | Start from the last archived month. A test covers a three-month stop |
| `raw` tables expire after 60 days | `renew_raw` rebuilds them with 15 days to spare |
| Every code change meant rebuilding the Docker image, about 10 minutes on a slow connection | Mount the source code into the container |

## Known limits

- **Three scheduled runs in a row cannot be shown yet.** The plan asks for them, and they take three days. To check, run `gh run list --workflow daily.yml --event schedule --limit 3`: the three lines must say `success`.
- **GitHub's cron is not guaranteed.** A run can start late, or be dropped when GitHub is overloaded. The next run catches up.
- **GitHub switches the cron off after 60 days without repository activity.** Its documentation does not say whether the daily commits to `data` count as activity, so this project does not rely on it. It uses no artificial commits either. If the cron stops, `gh workflow enable daily.yml` restarts it, the next run fills the gap, and expired tables are rebuilt from the archive.
- **A run that never starts sends no alert.** GitHub can notify about a failed run, not about a missing one. The dashboard should show the date of the data.
- **RTE's forecast for tomorrow may be missing at 16:17.** It was present at 20:00 on 28 December, and absent at 01:42 on 29 December for the next day. The time when it appears was not measured.
- **While the raw tables are rebuilt, they are incomplete.** A CI build at that moment can fail.
- **The `data` branch grows every day**, because Git keeps every version of the current month's files.
