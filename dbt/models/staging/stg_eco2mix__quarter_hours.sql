select
    date_heure as measured_at,
    case nature
        when 'Données temps réel' then 'real_time'
        when 'Données consolidées' then 'consolidated'
        when 'Données définitives' then 'final'
    end as data_status,
    consommation as demand_mw,
    prevision_j1 as rte_day_ahead_forecast_mw,
    nucleaire as nuclear_mw,
    gaz as gas_mw,
    charbon as coal_mw,
    fioul as oil_mw,
    hydraulique as hydro_mw,
    eolien as wind_mw,
    solaire as solar_mw,
    bioenergies as bioenergy_mw,
    pompage as pumped_storage_mw,
    ech_physiques as net_imports_mw,
    taux_co2 as co2_g_per_kwh
from {{ source('raw', 'eco2mix') }}
where month_key >= {{ var('first_month') }}
