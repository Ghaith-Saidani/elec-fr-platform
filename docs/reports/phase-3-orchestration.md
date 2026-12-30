# Phase 3 report: orchestration

29 December 2026. Code: [pull request 6](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/6), with a fix in [pull request 7](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/7).

## Summary

One Airflow DAG now runs the whole pipeline: it renews the raw tables when needed, ingests, checks freshness, builds and tests the dbt models, then publishes the archive. GitHub Actions executes it every day at 09:17, Paris time (16:17 until 30 December). The same DAG runs in local Docker with the full Airflow interface.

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

- **09:17, Paris time.** The first choice was 16:17, to show most of the day's demand. The first two scheduled runs started more than 5 hours late, so the run moved to the morning: a delay of 8 hours still ends on the same day. The minute is not round because GitHub delays jobs most at the start of an hour. The workflow uses GitHub's `timezone` option, so the time does not move with the clock changes.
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

## Results on GitHub Actions

Both runs were started by hand on 29 December 2026.

| Task | [First run](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/runs/52421657165) | [Second run](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/runs/52422135530) |
|---|---|---|
| `renew_raw` | 3 s | 3 s |
| `ingest` | 33 s, two files changed | 28 s, one file changed |
| `check_freshness` | 8 s | 9 s |
| `build_models` | 51 s, 51 steps passed | 48 s, 51 steps passed |
| `publish_archive` | 1 s, pushed | 2 s, pushed |
| **Whole DAG** | **100 s** | **94 s** |
| Whole job, with the installation | 2 min 49 s | 2 min 31 s |

**Safe to repeat.** After the second run, no table had a duplicate row and `fct_demand_hourly` was identical. Two small differences were explained:

- Open-Meteo had updated 30 values of its latest temperature, which no model uses. The forecast column used for training was identical.
- 20 values of `fct_generation_daily` differed by less than 0.00000000001 MW, which is rounding noise in averages.

**Fresh.** After the first run, the latest demand value in BigQuery was from 00:45 UTC, for a run at 01:02 UTC.

**A failure is visible.** The very [first run](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/runs/52420593809) failed: three attempts of `check_freshness`, then a red workflow. Nothing was built or published. The cause is in the table of problems below.

**No overlap.** A run that GitHub had delayed by 13 minutes started just before another one. The second waited, as intended. The delayed run was on the old code and was cancelled.

## Raw rebuild

January 2024 was removed from `raw.eco2mix` on purpose. `renew` found the gap and rebuilt both tables from the archive in 6 min 30 s, on a slow home connection. An earlier rebuild took about 2 min 30 s.

| Table | Rows | Content compared with before the test | New expiry |
|---|---|---|---|
| `raw.eco2mix` | 105,008 | identical | 27 February 2027 |
| `raw.open_meteo` | 210,240 | identical | 27 February 2027 |

The rebuild caused by a close expiry date was not seen for real. It uses the same code, and a unit test covers the date rule.

## Behaviour of `airflow dags test`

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
| The first run on GitHub failed: `dbt source freshness` needs the packages that only the next task installed. Local tests missed it because the packages were already in the folder | Install them in `check_freshness`, and test from a clean clone |
| `raw` tables expire after 60 days | `renew_raw` rebuilds them with 15 days to spare |
| Every code change meant rebuilding the Docker image, about 10 minutes on a slow connection | Mount the source code into the container |

## Incident of 30 December 2026

The second scheduled run failed, and no forecast was made for 31 December.

| Planned (Paris) | Started | Delay | Result |
|---|---|---|---|
| 29 December, 16:17 | 29 December, 22:51 | 6 h 34 min | Success |
| 30 December, 16:17 | 31 December, 00:36 | 8 h 19 min | Failure in `forecast`: "2027-01-01: 1 hours instead of 24" |

**Cause.** At 00:36 in Paris, it is still the day before in UTC. The weather download used the UTC date and stopped on 31 December. The forecast used the Paris date and asked for 1 January.

**What worked.** The forecast task stopped instead of publishing a wrong forecast, and the workflow turned red.

**Fix.**

- Both steps now use the date in Paris. Two tests repeat the case, and they fail without the fix.
- The run moved from 16:17 to 09:17. The forecast itself does not change, because it only uses demand from before midnight.

**Proof.** With the fix, a [run started by hand](https://github.com/Ghaith-Saidani/elec-fr-platform/actions/runs/52865070430) at 00:49 in Paris, in the same situation, stored the 24 hours of 1 January.

**What stays.** The forecast for 31 December is missing. It is not filled in afterwards, because a live forecast must be made in advance.

## Known limits

- **Three scheduled runs in a row are not shown yet.** The second one failed (see above), so the count starts again. To check, run `gh run list --workflow daily.yml --event schedule --limit 3`: the three lines must say `success`.
- **GitHub's cron is not guaranteed.** A run can start late, or be dropped when GitHub is overloaded. The next run catches up.
- **GitHub switches the cron off after 60 days without repository activity.** Its documentation does not say whether the daily commits to `data` count as activity, so this project does not rely on it. It uses no artificial commits either. If the cron stops, `gh workflow enable daily.yml` restarts it, the next run fills the gap, and expired tables are rebuilt from the archive.
- **A run that never starts sends no alert.** GitHub can notify about a failed run, not about a missing one. The dashboard should show the date of the data.
- **RTE's forecast for tomorrow will probably be missing in the morning.** It is not used by the model. It was present at 20:00 on 28 December, and absent at 01:42 on 29 December for the next day. The time when it appears was not measured.
- **While the raw tables are rebuilt, they are incomplete.** A CI build at that moment can fail.
- **The `data` branch grows every day**, because Git keeps every version of the current month's files.
