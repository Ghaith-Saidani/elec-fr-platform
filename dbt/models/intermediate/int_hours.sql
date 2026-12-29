-- One row per UTC hour, without gaps, from the first to the last hour of either source.
-- UTC never skips or repeats an hour. Local time does, twice a year.
with source_hours as (
    select hour_utc from {{ ref('int_demand_hourly') }}
    union all
    select hour_utc from {{ ref('int_temperature_hourly') }}
),

bounds as (
    select
        min(hour_utc) as first_hour,
        max(hour_utc) as last_hour
    from source_hours
),

hours as (
    select
        hour_utc,
        datetime(hour_utc, 'Europe/Paris') as local_time
    from
        bounds,
        unnest(generate_timestamp_array(first_hour, last_hour, interval 1 hour)) as hour_utc
)

select
    hours.hour_utc,
    hours.local_time,
    date(hours.local_time) as local_date,
    extract(hour from hours.local_time) as local_hour,
    -- BigQuery counts from Sunday = 1. Here Monday = 1 and Sunday = 7.
    mod(extract(dayofweek from hours.local_time) + 5, 7) + 1 as local_weekday,
    extract(month from hours.local_time) as local_month,
    holidays.holiday_date is not null as is_holiday,
    -- Same time on the clock, seven days earlier. This is not always 168 hours.
    -- One week after the autumn change, 02:00 matches two hours and the source only has the
    -- second. Going back 167 hours (7 days minus 1 hour) finds 03:00, which is never repeated,
    -- and the hour before it is the second 02:00.
    timestamp_sub(
        timestamp(datetime_sub(hours.local_time, interval 167 hour), 'Europe/Paris'),
        interval 1 hour
    ) as same_hour_last_week_utc
from hours
left join {{ ref('french_public_holidays') }} as holidays
    on date(hours.local_time) = holidays.holiday_date
