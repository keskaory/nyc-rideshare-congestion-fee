-- Trips per day by month, region and service, with the change from the same month a year earlier.
-- New months show up here as soon as they are loaded. A full rebuild is fine for about 10,000 input rows.
with monthly as (
    select
        cast({{ dbt.date_trunc('month', 'trip_date') }} as date) as month_start,
        region,
        service,
        sum(trips) as trips,
        sum(trips) / count(distinct trip_date) as trips_per_day
    from {{ ref('stg_trips_by_region') }}
    group by 1, 2, 3
)

select
    *,
    100 * (trips_per_day / lag(trips_per_day, 12) over (partition by region, service order by month_start) - 1) as change_from_last_year_pct
from monthly
