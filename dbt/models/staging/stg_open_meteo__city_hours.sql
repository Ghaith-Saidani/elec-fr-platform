-- The source also has the latest temperature, close to what was observed. It is left out here
-- on purpose: nothing built on this model can leak the future into the forecast.
select
    time as hour_utc,
    city,
    temperature_2m_previous_day2 as temperature_forecast_c
from {{ source('raw', 'open_meteo') }}
where month_key >= {{ var('first_month') }}
