-- Main table for the forecast and the dashboard. Hours to come have no demand yet.
select
    hours.hour_utc,
    hours.local_time,
    hours.local_date,
    hours.local_hour,
    hours.local_weekday,
    hours.local_month,
    hours.is_holiday,
    demand.data_status,
    demand.demand_mw,
    last_week.demand_mw as baseline_mw,
    demand.rte_forecast_mw,
    temperatures.temperature_forecast_c
from {{ ref('int_hours') }} as hours
left join {{ ref('int_demand_hourly') }} as demand
    on hours.hour_utc = demand.hour_utc
left join {{ ref('int_demand_hourly') }} as last_week
    on hours.same_hour_last_week_utc = last_week.hour_utc
left join {{ ref('int_temperature_hourly') }} as temperatures
    on hours.hour_utc = temperatures.hour_utc
