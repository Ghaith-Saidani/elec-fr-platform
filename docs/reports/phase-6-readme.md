# Phase 6 report: README and audit

29 December 2026. Code: [pull request 13](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/13).

## Summary

The README now explains the project in one minute, in English and in French. Setup details moved to a separate guide. Every number in both READMEs was recomputed or traced to a measurement, the setup was tried from a fresh clone, and the repository was searched for secrets. The audit found small problems, all fixed except two, listed below.

**One goal of the plan is not proven yet**: three scheduled runs in a row. The dashboard went online after this audit.

## What was built

| File | Role |
|---|---|
| `README.md`, `README.fr.md` | Same content in both languages: purpose, diagram, results, choices, limits, cost |
| `docs/running.md` | Setup guide: dashboard, tests, Google Cloud, each command of the pipeline |
| `docs/plan.md` | An honest status for each phase |

## Choices

| Choice | Why | Alternatives |
|---|---|---|
| **Two README files** | Each reader gets a full page in one language | One bilingual file: twice as long |
| **Reports and guide in English only** | One version to keep correct | Translating everything: seven more files that can drift apart |
| **Mermaid diagram** | Text in Git, drawn by GitHub | An image: must be drawn again after each change |
| **RTE's two scores in the main table** | Showing only the published forecast would suggest a win that is not real | A note at the bottom: easy to miss |
| **Limits before the links** | A reader sees what is not proven without opening a report | Keeping limits in the reports |

## Audit

### Numbers

| Number | Check | Result |
|---|---|---|
| Errors of the model, baseline and RTE, 2025 and 2026 | Recomputed from the Parquet archive by a separate script, without project code. The published forecasts of the model and the offset correction were read from the backtest file | Equal, on the same 8,759 and 8,685 hours |
| Same errors | Both backtests run again with the project's code | Score files identical, byte for byte |
| Real-time data: 887 and 1,242 MW | Same separate script | Equal, on 1,392 hours |
| Choice of the model on 2025 | `compare` run again | Same three scores: 1,000, 1,641 and 1,808 MW |
| Baseline and RTE | `dbt show --select benchmark_scores` | Same errors |
| Cold days: 1,774 MW | Read in the score file, which the second backtest reproduced | Equal |
| 2.48 MB per dbt build | Size of the tables, read in BigQuery | Equal |
| 15% of the storage quota a year | Traced to the [phase 2 report](phase-2-dbt.md). It is an estimate | Sum checked |
| Number of tests | Counted by pytest and dbt | 93 unit, 30 dashboard, 4 DAG, 4 sandbox, 34 dbt data and 7 dbt unit tests |
| 0 € | Billing state of the project, read with `gcloud` | Off |

The numbers and links of the two READMEs were also compared by a script: they are the same.

### Fresh clone

The guide was followed in an empty folder, on Windows, with the existing Google Cloud project.

| Step | Result |
|---|---|
| Installation of both Python environments, archive in `data/` | Works |
| Lint, unit tests, dashboard tests, sandbox tests | Pass |
| `dbt deps`, `dbt source freshness`, `dbt show` | Pass |
| `renew` | Tables complete, nothing to do |
| `terraform init` without the state, then `validate` | Valid. The first download failed on the network, the second worked |
| Docker image, then the whole DAG with `airflow dags test` | Success in 97 s: 51 dbt steps passed, the stored forecast was kept, nothing was pushed |

The image takes about 8 minutes to build on this connection. Not tried: `terraform apply` on a new project, because it would create cloud resources, and the Airflow interface, already tested in [phase 3](phase-3-orchestration.md).

### Privacy and links

| Check | Result |
|---|---|
| Tokens, keys, passwords, personal email, local paths, computer name, in every version of every file on `main`, `data` and the pull requests | None |
| Terraform state, `*.tfvars` or Parquet on `main` | None |
| Hidden data in the two screenshots | None |
| Authors of the commits on `main` and `data` | One author, with GitHub's no-reply address |
| 27 external links, and all relative links | One dead link, fixed |
| Diagrams | Looked at on GitHub, in both languages |

The Google project number and the address of the service account are visible in the workflows. They are identifiers, not secrets: Google only accepts a login from this repository.

## Problems found

| Problem | Solution |
|---|---|
| The link to the Licence Ouverte led to the home page of another site, in the dashboard and in the archive's README | Replaced by the page of the licence on data.gouv.fr |
| Two texts of the dashboard were never used | Removed |
| Some comments and help texts were out of date: `renew`, the scope of `Warehouse`, the content of the archive, the "at least two days" rule, which is about demand only | Corrected |
| The phase 5 documents read as if the app were online | They said that it was pending, until the deployment on 29 December |
| The guide did not say how to fill the tables of a new project | `renew` is now the first step after getting the archive |
| Windows blocked `sqlfluff.exe` in the new environment | `python -m sqlfluff` works, and the guide says so |

## Known limits

- **No scheduled run had happened at the time of the audit.** The [phase 3 report](phase-3-orchestration.md#incident-of-30-december-2026) tells what happened next.
- **Old commits remain under pull requests 1 to 3.** They date from before a cleanup of the history and are not part of `main`. Only GitHub's support can delete them.
- **The first separate script disagreed on one hour a year.** The cause was in the script, not in the project: it read the repeated autumn hour the wrong way. This hour is a good place to look when two calculations differ.
