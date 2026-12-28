# Phase 1 report: ingestion

29 December 2026. Code: [pull request 2](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/2). Data: [`data` branch](https://github.com/Ghaith-Saidani/elec-fr-platform/tree/data).

## Summary

The pipeline downloads French electricity data (éco2mix) and temperatures (Open-Meteo), checks them, keeps them in a permanent Parquet archive and loads them into BigQuery. The history from 1 January 2024 to 29 December 2026 is in place. Loading a month twice gives the same table.

## What was built

```mermaid
flowchart LR
    A[éco2mix API] --> C[Download one UTC month]
    B[Open-Meteo API] --> C
    C --> D{Valid?}
    D -- no --> E[Fail, keep previous data]
    D -- yes --> F{Changed?}
    F -- no --> G[Nothing to write]
    F -- yes --> H[Replace the month in BigQuery raw]
    H --> I[Replace the month in the Parquet archive]
```

| File | Role |
|---|---|
| `api.py` | HTTP calls with timeouts and retries |
| `eco2mix.py` | Download, merge and validate demand and generation |
| `open_meteo.py` | Download and validate temperatures; city weights |
| `archive.py` | Read and write the monthly Parquet files |
| `warehouse.py` | Replace one month in BigQuery |
| `__main__.py` | Commands: `daily`, `backfill`, `load` |

**Validation.** An éco2mix month is rejected if it is empty, if any quarter-hour older than 6 hours is missing, or if more than 5% of half-hours have no demand. A weather month is rejected if any hour, city or expected temperature is missing. A rejected month leaves the previous data untouched, does not stop the other months, and makes the command exit with an error.

**Corrections.** RTE publishes real-time data, then consolidated data, then final data. The daily command downloads every month that is not final yet and keeps the most reliable version of each row.

## Technology choices

| Choice | Why | Alternatives |
|---|---|---|
| **Python with `requests`** | Two simple HTTP APIs and small volumes | An ingestion tool such as Airbyte or dlt: more to install and explain than the problem needs |
| **A short retry loop** | It also retries responses cut off in the middle, and is easy to test | `urllib3` retries do not cover an error while the body is being read; `tenacity` adds a dependency |
| **Parquet** | Typed, compressed and readable by most data tools | CSV loses types; JSON is much larger |
| **PyArrow** | Writes Parquet with an explicit schema, so a wrong type fails early | pandas can turn integers with nulls into decimals; DuckDB would also work |
| **A Git branch as permanent storage** | Free, public and versioned. An orphan branch keeps data out of the code history | Cloud Storage needs a billing account; the BigQuery sandbox deletes tables after 60 days |
| **Whole-month replacement** | Safe to repeat, and works in the sandbox | `MERGE` is rejected by the sandbox; appending would create duplicates |
| **Monthly files** | 72 small files, and a correction rewrites only one | Daily files would be about 30 times more numerous; yearly files would be rewritten every day |
| **`argparse`** | Included in Python, enough for three commands | Click or Typer |

## Results

### Data

| | `raw.eco2mix` | `raw.open_meteo` |
|---|---|---|
| One row per | quarter-hour | city and hour |
| Rows | 105,008 | 210,048 |
| Months | 36 | 36 |
| Duplicates | 0 | 0 |
| Missing rows | 12 (clock changes, see below) | 0 |
| Archive size | 2.4 MB | 0.6 MB |
| BigQuery size | 11.1 MB | 8.6 MB |

- **éco2mix by status:** 70,164 final rows, 29,180 consolidated and 5,664 real-time.
- **Demand:** one past half-hour has no value, 31 December 2025 at 23:00 UTC. It is also missing in the source.
- **Forecast temperature:** 3,744 empty values, all before 20 January 2024 at 12:00 UTC, when the Open-Meteo archive starts.
- **Consistency:** generation plus pumped storage and exchanges differs from demand by 75 MW on average for final data, 102 MW for consolidated and 93 MW for real-time. The largest difference is 1,936 MW, in real-time data. Demand ranges from 30,311 to 90,255 MW.

### Repeatability

| Test | Result |
|---|---|
| Load March 2024 again into BigQuery | Same row counts, distinct keys and sums in both tables |
| Download March and April 2024 again | Both sources unchanged, nothing rewritten |
| Run the daily command after the backfill | 12 éco2mix months unchanged; only December 2026 rewritten, for both sources |

### Time and quota

| Operation | Time |
|---|---|
| Backfill of 36 months, three processes in parallel | 34 seconds |
| `load --rebuild` of both tables (72 loads) | about 2 min 30 s |
| `daily --load` | about 30 seconds |
| 49 unit tests | about 6 seconds |

All loads of this phase wrote 21.3 MB, about 0.2% of the sandbox's lifetime storage of 10 GiB. The cost is 0 €.

## Problems and solutions

| Problem | Solution |
|---|---|
| In spring, the source publishes the local hour 02:00-02:45, which does not exist, with the same UTC times as 03:00-03:45. The two versions have different forecasts and sometimes different demand | Keep the 03:xx rows, which are the real hour |
| In autumn, the repeated hour is published once, so 00:00-00:45 UTC is missing | Accept this known gap only, and leave it visible instead of inventing values |
| Some numbers arrive as text, and the affected columns differ between the two datasets | Convert every number explicitly and fail on anything else |
| For days after tomorrow, the "two days ahead" forecast does not exist yet, and the API returns the latest forecast instead | Stop at the end of tomorrow |
| Reloading a table does not extend its 60-day life, even when the whole table is replaced | `load --rebuild` deletes and recreates the tables, after reading the whole archive |
| A failed BigQuery load could be forgotten, because the next run would see an unchanged archive | Load BigQuery first and write the archive after, so the month still counts as changed |
| Windows application control on the development machine blocks parts of PyArrow 26 and 27 | Use PyArrow 25.0.1, which is allowed. The exact pin also keeps file bytes stable |

## Known limits

- **Nothing is scheduled yet.** The daily command is run by hand until phase 3.
- **The tables expire on 26 February 2027** unless `load --rebuild` runs before. They are incomplete while it runs.
- **The autumn hour cannot be recovered** from this source.
- **RTE's forecast for tomorrow may appear late.** On 29 December at 00:48 Paris time, the real-time dataset stopped at the end of 29 December. This must be checked at the hour the daily run will use.
- **A final month is not checked again** by the daily command. If RTE changed one, `backfill` would be needed.
- **City weights are an approximation.** Each city stands for the climate of whole regions.
- **Retries were not needed during the backfill.** They are covered by unit tests only.
