-- Errors of the naive baseline and of RTE's forecast, on the hours where both can be scored.
-- Run with: dbt show --select benchmark_scores
select
    extract(year from local_date) as year,
    count(*) as hours,
    round(avg(abs(baseline_mw - demand_mw))) as baseline_mae_mw,
    round(100 * avg(abs(baseline_mw - demand_mw) / demand_mw), 2) as baseline_mape_pct,
    round(avg(abs(rte_forecast_mw - demand_mw))) as rte_mae_mw,
    round(100 * avg(abs(rte_forecast_mw - demand_mw) / demand_mw), 2) as rte_mape_pct
from {{ ref('fct_demand_hourly') }}
where
    demand_mw is not null
    and baseline_mw is not null
    and rte_forecast_mw is not null
group by year
order by year
