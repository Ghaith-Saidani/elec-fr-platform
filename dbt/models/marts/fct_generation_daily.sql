-- Average power by source and local day, for the energy mix of the dashboard.
-- A complete day has 48 half-hours, or 46 when the clock moves forward. Shorter days, such as
-- today, are left out: a morning without solar power is not comparable with a whole day.
{% set measures = [
    'demand', 'nuclear', 'gas', 'coal', 'oil', 'hydro', 'wind', 'solar', 'bioenergy',
    'pumped_storage', 'net_imports'
] %}
select
    date(measured_at, 'Europe/Paris') as local_date,
    {% for measure in measures -%}
        avg({{ measure }}_mw) as {{ measure }}_mw,
    {% endfor -%}
    avg(co2_g_per_kwh) as co2_g_per_kwh
from {{ ref('stg_eco2mix__quarter_hours') }}
where
    demand_mw is not null
    and extract(minute from measured_at) in (0, 30)
group by local_date
having count(*) >= 46
