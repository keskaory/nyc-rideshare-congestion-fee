-- Uber and Lyft trips per day in the fee zone by time of day, 2024 vs 2025.
with yearly as (
    select
        case
            when h.trip_hour >= 23 or h.trip_hour < 5 then '11pm to 5am'
            when h.trip_hour < 19 then '5am to 7pm'
            else '7pm to 11pm'
        end as time_of_day,
        d.trip_year,
        sum(h.trips) / count(distinct h.trip_date) as trips_per_day
    from {{ ref('stg_trips_hourly') }} as h
    inner join {{ ref('dim_dates') }} as d on h.trip_date = d.trip_date
    where d.is_comparable and h.area = 'Fee zone'
    group by all
)

select
    *,
    100 * (trips_per_day / lag(trips_per_day) over (partition by time_of_day order by trip_year) - 1) as change_pct
from yearly
