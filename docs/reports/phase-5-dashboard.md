# Phase 5 report: dashboard

29 December 2026. Code: [pull request 11](https://github.com/Ghaith-Saidani/elec-fr-platform/pull/11).

## Summary

A one-page Streamlit app shows tomorrow's forecast, how good the model is, and how French electricity is generated. It is in French and English, and reads public files only: no database, no login, no secret.

**It is online: [elec-fr-platform.streamlit.app](https://elec-fr-platform.streamlit.app).** It runs on the free plan of Streamlit Community Cloud, from the `main` branch, with Python 3.12 and no secret. A merge into `main` updates it.

![The dashboard](../images/dashboard.jpg)

## What the page shows

1. **The date of the data**, or a warning when it is old.
2. **Tomorrow's forecast**, after today's measured demand, with the same hours last week and RTE's forecast when it is available.
3. **Live results**: the error of the forecasts really made in advance. Until the first one can be measured, a message says so.
4. **The 2026 test**: average errors, the honest comparison with RTE, and any seven days of the year hour by hour.
5. **The generation mix** of the last 30 days, with the CO2 rate and exports.
6. **Credits**: RTE through ODRÉ, Open-Meteo, their licences, and the link to the code.

Live forecasts and the backtest are never on the same chart. Each section has a label, "Live" or "Replay, not live", and the two tables are built by separate functions from separate files.

## What was built

| File | Role |
|---|---|
| `dashboard/feed.py` | Downloads the files, checks them, prepares the tables. Does not know Streamlit |
| `dashboard/charts.py` | Charts and colours |
| `dashboard/texts.py` | Every sentence in both languages, number and date formats |
| `dashboard/app.py` | The page |
| `dashboard/requirements.txt` | Five pinned packages |
| `.streamlit/config.toml` | Theme. Streamlit wants it at the root of the repository |
| `tests/dashboard/` | 30 tests |

```powershell
py -3.12 -m venv .dashboard-venv
.dashboard-venv\Scripts\pip install -r dashboard\requirements.txt pytest==9.2.0
.dashboard-venv\Scripts\streamlit run dashboard\app.py
.dashboard-venv\Scripts\pytest tests\dashboard
```

## Technology choices

| Choice | Why | Alternatives |
|---|---|---|
| **Streamlit** | A page in Python only, with free public hosting | Dash: more control, more code. A static site: no sleep, but JavaScript to maintain. Looker Studio: needs BigQuery, whose tables expire here |
| **Streamlit Community Cloud** | Free, and deploys from the public repository | Hugging Face Spaces, Render: also free, one more account |
| **Altair** | Already installed with Streamlit, and good at layered charts with a shared tooltip | Plotly: one more large package |
| **Files over HTTPS** | No credentials in a public app, and it works when BigQuery tables have expired | BigQuery: needs a key and a login |
| **Separate requirements** | The app installs 5 packages and their dependencies, not Airflow, dbt or the BigQuery client | One shared file: slower start, more memory |

## Design choices

- **The browser never converts a time.** The axis holds plain numbers, and Python writes the Paris labels. A visitor in Montréal sees the same page, and days of 23 or 25 hours keep their real length. In the tooltip, the hour repeated in autumn carries its UTC offset.
- **The same hours for every score.** An hour counts only if demand, model, baseline and RTE all exist, as in phase 4.
- **A failure is not kept.** Files are cached for ten minutes. If one download fails, the cache is cleared, so the next visit tries again.
- **A missing file is not an error.** Next month's file does not exist yet, and that is normal. A file that cannot be reached or read shows a message, and the rest of the page still works.
- **Old data.** The warning appears when the last run is more than 36 hours old, or the last measured hour more than 48. The daily run can start a few hours late without raising it.
- **Colours** were checked with a colour-blindness script in both themes. The order of the sources in the bars was chosen by this check. Every chart also has a table.
- **Language.** The link decides (`?lang=fr`), then the browser.

## Checks

| Check | Result |
|---|---|
| Displayed numbers against a separate calculation from the raw files, without the app's code | Equal: peak, average and weekly change of the forecast, all eight average errors with their percentages, and the generation mix of two days |
| Desktop and phone width, light and dark, French and English | Looked at in a browser. Two problems found and fixed, below |
| Live results, old data and failed downloads | Looked at with made-up files, because the real data has none of these yet |
| Public link, in a new browser without a login | The whole page loads in French and in English. The peak and the average of the forecast are equal to the published file |
| Tests | 30 pass in about 10 seconds. The CI job takes 36 seconds with the installation |

## Measured results

| | |
|---|---|
| Files read per refresh | 9 files, 376 kB |
| Download and preparation | 1.4 to 1.8 s on a home connection |
| First deployment, from the click to the page with its data | Less than one minute |
| Memory of the server after a few visits | 182 MB on Windows. Streamlit's documentation gives at least 690 MB per app on Community Cloud |

## Problems and solutions

| Problem | Solution |
|---|---|
| `?lang=fr` was ignored: Streamlit's automatic link compares it with the text of the button | Read and write the parameter ourselves. A test covers it |
| The label of the peak was crossed by another line | A halo in the background colour |
| A module called `data` clashed with the `data/` folder of the archive | Renamed `feed` |
| Chart legends do not wrap on a phone | Legends are written in HTML |
| pandas and the browser can each shift times | See "The browser never converts a time" |

## Known limits

- **The app sleeps after 12 hours without a visit**, and the next visitor has to wake it. The time this takes has not been measured.
- **Live results start on 30 December 2026.** Under two weeks of hours, the page says that this is too few to conclude.
- **Live scores cover the last 31 days**, not the whole history.
- **The backtest does not move.** It stops on 28 December 2026 until it is run again by hand.
- **GitHub may limit downloads.** The app makes few requests thanks to the cache, and shows a message if one is refused.
