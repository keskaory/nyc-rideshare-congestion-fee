-- 2024 vs 2025 for Uber and Lyft, by area, for each company and both together.
with yearly as (
    select
        h.area,
        coalesce(h.company, 'Both') as company,
        d.trip_year,
        sum(h.trips) / count(distinct h.trip_date) as trips_per_day,
        sum(h.rider_total) / sum(h.trips_with_fare) as avg_rider_cost,
        sum(h.base_fare) / sum(h.trips_with_fare) as avg_base_fare,
        sum(h.driver_pay) / sum(h.trips) as avg_driver_pay,
        sum(h.wait_minutes) / sum(h.trips_with_wait) as avg_wait_minutes
    from {{ ref('stg_trips_hourly') }} as h
    inner join {{ ref('dim_dates') }} as d on h.trip_date = d.trip_date
    where d.is_comparable
    group by grouping sets ((h.area, d.trip_year), (h.area, h.company, d.trip_year))
    -- Leave out a year that is still in progress.
    having count(distinct h.trip_date) = 361
)

select
    *,
    100 * (trips_per_day / lag(trips_per_day) over same_group - 1) as trips_change_pct,
    100 * (avg_rider_cost / lag(avg_rider_cost) over same_group - 1) as rider_cost_change_pct,
    100 * (avg_driver_pay / lag(avg_driver_pay) over same_group - 1) as driver_pay_change_pct,
    100 * (avg_wait_minutes / lag(avg_wait_minutes) over same_group - 1) as wait_change_pct
from yearly
window same_group as (partition by area, company order by trip_year)
