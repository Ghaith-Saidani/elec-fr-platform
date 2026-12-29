-- Fails a year before the seed runs out. Without it, holidays would silently become normal days.
select max(holiday_date) as last_holiday
from {{ ref('french_public_holidays') }}
having extract(year from max(holiday_date)) <= extract(year from current_date('Europe/Paris'))
