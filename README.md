# Data archive

Monthly Parquet files written by the [elec-fr-platform](https://github.com/Ghaith-Saidani/elec-fr-platform) pipeline. This is the permanent copy: BigQuery sandbox tables expire after 60 days. This branch holds data only and shares no history with `main`.

```
eco2mix/YYYY-MM.parquet      French demand and generation, every 15 minutes
open_meteo/YYYY-MM.parquet   Temperature for 8 cities, hourly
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

## Sources and licences

- **éco2mix**: RTE, published by [ODRÉ](https://odre.opendatasoft.com/), [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/).
- **Weather data by [Open-Meteo.com](https://open-meteo.com/)**, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Changes made: columns selected, one row kept per timestamp, text converted to numbers, one temperature column renamed.
