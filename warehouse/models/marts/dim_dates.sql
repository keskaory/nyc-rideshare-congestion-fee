-- One row per day, with the rule for which days can be compared across years.
select distinct
    trip_date,
    cast(extract(year from trip_date) as integer) as trip_year,
    trip_date >= date '2025-01-05' as fee_active,
    -- The fee began on January 5. Dropping February 29 too leaves the same 361 days in each full year.
    strftime(trip_date, '%m%d') >= '0105' and strftime(trip_date, '%m%d') != '0229' as is_comparable
from {{ ref('stg_trips_by_region') }}
