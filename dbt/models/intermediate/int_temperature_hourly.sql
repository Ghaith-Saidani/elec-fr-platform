-- National temperature: average of the cities, weighted by population.
-- If one city is missing the result is null, because the weights would no longer cover France.
select
    temperatures.hour_utc,
    if(
        count(temperatures.temperature_forecast_c)
        = (select count(*) from {{ ref('city_weights') }}),
        sum(temperatures.temperature_forecast_c * weights.weight) / sum(weights.weight),
        null
    ) as temperature_forecast_c
from {{ ref('stg_open_meteo__city_hours') }} as temperatures
inner join {{ ref('city_weights') }} as weights
    on temperatures.city = weights.city
group by temperatures.hour_utc
