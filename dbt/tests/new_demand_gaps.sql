-- Past hours without demand that are not in the `known_demand_gaps` seed.
-- A few new gaps are a warning to investigate. More than a day of them stops the build.
{{ config(warn_if='> 0', error_if='> 24') }}

with last_measure as (
    select max(hour_utc) as hour_utc
    from {{ ref('fct_demand_hourly') }}
    where demand_mw is not null
)

select demand.hour_utc
from {{ ref('fct_demand_hourly') }} as demand
cross join last_measure
left join {{ ref('known_demand_gaps') }} as known
    on demand.hour_utc = known.hour_utc
where
    demand.demand_mw is null
    and demand.hour_utc < last_measure.hour_utc
    and known.hour_utc is null
