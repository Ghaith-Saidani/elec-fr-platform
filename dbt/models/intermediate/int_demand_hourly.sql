-- History only has demand at :00 and :30, so the same two values are used everywhere.
-- An hour with a missing half stays null: averaging one half would bias it.
select
    timestamp_trunc(measured_at, hour) as hour_utc,
    -- If the two halves differ, max() keeps 'real_time', the least reliable.
    max(data_status) as data_status,
    if(count(demand_mw) = 2, avg(demand_mw), null) as demand_mw,
    if(
        count(rte_day_ahead_forecast_mw) = 2, avg(rte_day_ahead_forecast_mw), null
    ) as rte_forecast_mw
from {{ ref('stg_eco2mix__quarter_hours') }}
where extract(minute from measured_at) in (0, 30)
group by hour_utc
