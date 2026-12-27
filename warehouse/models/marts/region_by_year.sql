-- Trips per day by region and year, with taxis, for Uber and Lyft, taxis and everything together.
with trips as (
    select
        *,
        case when service = 'Taxi' then 'Taxi' else 'Uber + Lyft' end as service_type
    from {{ ref('stg_trips_by_region') }}
),

yearly as (
    select
        t.region,
        coalesce(t.service_type, 'All three') as service_group,
        d.trip_year,
        sum(t.trips) / count(distinct t.trip_date) as trips_per_day,
        sum(t.app_fare_trips) / count(distinct t.trip_date) as app_fare_trips_per_day
    from trips as t
    inner join {{ ref('dim_dates') }} as d on t.trip_date = d.trip_date
    where d.is_comparable
    group by grouping sets ((t.region, d.trip_year), (t.region, t.service_type, d.trip_year))
    -- Leave out a year that is still in progress.
    having count(distinct t.trip_date) = 361
)

select
    *,
    100 * (trips_per_day / lag(trips_per_day) over (partition by region, service_group order by trip_year) - 1) as change_pct
from yearly
