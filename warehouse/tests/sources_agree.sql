-- Uber and Lyft trips per day must match between the hourly and region tables.
with hourly as (
    select trip_date, company, area = 'Fee zone' as fee_zone, sum(trips) as trips from {{ ref('stg_trips_hourly') }} group by all
),
regions as (
    select trip_date, service, region = 'Fee zone' as fee_zone, sum(trips) as trips from {{ ref('stg_trips_by_region') }} group by all
)
select h.*, r.trips as region_trips
from hourly as h
left join regions as r on h.trip_date = r.trip_date and h.company = r.service and h.fee_zone = r.fee_zone
where r.trips is distinct from h.trips
