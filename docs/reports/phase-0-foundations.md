# Phase 0 report: foundations

29 December 2026. Code: [pull request 1](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/1).

## Summary

This phase checked the limits of every free service, then built the base of the project: a tested Python package, continuous integration, and the Google Cloud resources described as code. The limits shaped the design, so the riskiest assumptions were tested on a real BigQuery sandbox before anything was built on them.

## What was built

| Part | Content |
|---|---|
| `src/elec_fr/warehouse.py` | `load_month`, which replaces one month of a BigQuery table |
| `tests/unit` | Fast tests without network access |
| `tests/sandbox` | Four tests against the real BigQuery sandbox |
| `infra/` | Terraform for five datasets, one service account and its permissions, and GitHub login |
| `.github/workflows/ci.yml` | Lint, unit tests, Terraform validation and sandbox tests, in parallel |

## Technology choices

| Choice | Why | Alternatives |
|---|---|---|
| **BigQuery sandbox** | A real cloud warehouse, free without a bank card | Snowflake's free offer is a time-limited trial; DuckDB is free but does not show cloud skills |
| **Terraform** | Resources can be reviewed, repeated and checked for drift | Creating them by hand in the console leaves no trace |
| **Local Terraform state** | A shared state in Cloud Storage needs a billing account | Acceptable for one developer, not for a team |
| **GitHub Actions** | Free for public repositories, next to the code | GitLab CI or a self-hosted server: more to maintain |
| **Keyless login** (Workload Identity Federation) | GitHub receives a short-lived token, so there is no key to leak | A service account key in GitHub Secrets works, but lives until it is revoked |
| **pytest** | The standard Python test tool; markers separate fast tests from cloud tests | `unittest` |
| **Ruff** | One fast tool for linting and formatting | Flake8, isort and Black together |

## Key decision: whole-month replacement

Loads must be safe to repeat. The usual answer is `MERGE`, but the sandbox rejects it. Daily partitions do not work either, because the sandbox deletes partitions older than 60 days.

Each month is therefore an integer partition such as `202401`, and a load replaces it completely. The function also refuses an empty list, so a failed download cannot erase a month.

## Results

| Assumption tested on the real sandbox | Result |
|---|---|
| Loading a month twice gives the same table, and months from 2024 are kept | Confirmed |
| Rows from 2024 disappear from a table partitioned by date | Confirmed |
| `DELETE` is rejected because billing is off | Confirmed |
| Tables expire within 60 days | Confirmed |

- Terraform created 20 resources, and a second plan showed no difference.
- The four sandbox tests took 13 seconds locally. The whole CI job took 23 seconds.
- Keyless login works without a billing account, although Google's guide lists billing as a prerequisite.
- The cost is 0 €. The `DELETE` test would fail if billing were ever turned on.

## Problem and solution

The first CI run could not use the service account: Google answered `PERMISSION_DENIED`. The configuration was correct, but the new permission had only just been created. The same job passed when it was run again a few minutes later, without any change.

## Known limits

- **10 GiB of storage for life.** Deleting data does not give space back, so every write counts.
- **Tables last 60 days at most.** A permanent copy is needed outside BigQuery. Phase 1 adds it.
- **The Terraform state exists on one computer only.** If it is lost, the resources must be imported again.
