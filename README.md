# Data archive

Monthly Parquet files written by the [elec-fr-platform](https://github.com/Ghaith-Saidani/elec-fr-platform) pipeline. This is the permanent copy: BigQuery sandbox tables expire after 60 days. This branch holds data only and shares no history with `main`.

```
eco2mix/YYYY-MM.parquet      French demand and generation, every 15 minutes
open_meteo/YYYY-MM.parquet   Temperature for 8 cities, hourly
dashboard/                   Forecasts and clean tables, for the public dashboard
```

Files start in January 2024. Months and timestamps are in UTC.

## eco2mix

Power is in MW. Column names are those of the source.

| Column | Meaning |
|---|---|
| `date_heure` | Start of the quarter-hour, UTC |
| `nature` | Real-time, consolidated or final data |
| `consommation` | Demand |
| `prevision_j1`, `prevision_j` | RTE demand forecast made the day before, and the same day |
| `nucleaire`, `gaz`, `charbon`, `fioul`, `hydraulique`, `eolien`, `solaire`, `bioenergies` | Generation by source |
| `pompage`, `ech_physiques` | Pumped storage and net exchanges with neighbours (negative when France exports) |
| `taux_co2` | gCO2 per kWh generated |

Known limits:

- Consolidated and final data has demand and generation only at :00 and :30. The rows at :15 and :45 hold forecasts.
- 00:00-00:45 UTC is missing on the last Sunday of October, because the source publishes the repeated hour once.
- Demand is missing at 2025-12-31 23:00 UTC in the source.
- The last rows of the current month have no demand yet.

## open_meteo

| Column | Meaning |
|---|---|
| `time` | Hour, UTC |
| `city` | Bordeaux, Lille, Lyon, Marseille, Nantes, Paris, Strasbourg, Toulouse |
| `temperature_2m_previous_day2` | °C, as forecast two days ahead. Empty before 2024-01-20 12:00 UTC |
| `temperature_2m_not_for_training` | °C, from the latest model run (`temperature_2m` in the source). Not known the day before, so it must not be used to train a forecast |

## dashboard

Small files that can be read without a login. Times are in UTC, except `local_time`, which is the time on the clock in Paris. Power is in MW.

| File | Content | Changes |
|---|---|---|
| `forecast/YYYY-MM.csv` | **Live forecasts**, one row per hour, in the file of the target month (Paris) | A day is added at the end, once. Stored days are never rewritten |
| `backtest/YYYY.parquet` | **Backtest**, not live: past days replayed later with the data before the cutoff | Only by hand |
| `backtest/YYYY-scores.csv` | Error of each forecast, overall and by group | Only by hand |
| `demand/YYYY-MM.parquet` | Hourly demand, baseline, RTE forecast and temperature, to the end of tomorrow | Only the months that changed |
| `generation/YYYY-MM.parquet` | Average power by source, one row per complete day | Only the months that changed |
| `status.json` | `updated_at_utc`, and `last_demand_hour_utc`, the last hour with demand | Every run |

**forecast**

| Column | Meaning |
|---|---|
| `hour_utc`, `local_time` | Hour that is forecast |
| `forecast_mw` | Forecast of the model |
| `rte_forecast_mw` | RTE's forecast as seen at that moment. Empty if it was not published yet |
| `cutoff_utc` | No demand after this time was used: 00:00 in Paris, the day before the target |
| `made_at_utc` | When the forecast was made |
| `model` | Name and version of the model |

**demand and backtest**

| Column | Meaning |
|---|---|
| `data_status` | `real_time`, `consolidated` or `final` |
| `demand_mw` | Average demand of the hour |
| `baseline_mw` | Demand at the same clock time seven days earlier |
| `rte_forecast_mw` | RTE's forecast made the day before |
| `temperature_forecast_c` | National temperature forecast about two days ahead (`demand` only) |
| `forecast_mw` | Forecast of the model, trained on past days only (`backtest` only) |
| `rte_corrected_mw` | RTE's forecast minus its average error at that hour over 28 past days (`backtest` only) |

**scores**: `grouped_by` (`all`, `month`, `hour`, `holiday`, `cold_day`, `data_status`), `group`, `forecast` (`model`, `baseline`, `rte`, `rte_corrected`), `hours`, `mae_mw`, `mape_pct`, `bias_mw`. A cold day has an average forecast temperature below 5 °C. All forecasts are scored on the same hours.

**generation**: `local_date`, `demand_mw`, one column per source, `pumped_storage_mw`, `net_imports_mw`, `co2_g_per_kwh`.

## Sources and licences

- **éco2mix**: RTE, published by [ODRÉ](https://odre.opendatasoft.com/), [Licence Ouverte 2.0](https://www.data.gouv.fr/pages/legal/licences/etalab-2-0).
- **Weather data by [Open-Meteo.com](https://open-meteo.com/)**, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Changes made: columns selected, one row kept per timestamp, text converted to numbers, one temperature column renamed.
