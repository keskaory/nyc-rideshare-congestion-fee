-- The headline numbers in the README. If the data changes, this fails until the README is updated.
with expected as (
    select 'zone' as name, -3.6 as value
    union all select 'elsewhere', 4.9
    union all select 'uber zone', -7.9
    union all select 'lyft zone', 9.2
    union all select 'zone with taxis', 1.6
    union all select '11pm to 5am', -8.1
    union all select '5am to 7pm', -1.8
),
actual as (
    select case when company = 'Both' and area = 'Fee zone' then 'zone' when company = 'Both' then 'elsewhere'
        when area = 'Fee zone' then lower(company) || ' zone' end as name, trips_change_pct as value
    from {{ ref('year_comparison') }} where trip_year = 2025
    union all
    select 'zone with taxis', change_pct from {{ ref('region_by_year') }}
    where trip_year = 2025 and region = 'Fee zone' and service_group = 'All three'
    union all
    select t.time_of_day, t.change_pct from {{ ref('trips_by_time_of_day') }} as t where t.trip_year = 2025
)
select e.name, e.value as expected, a.value as actual
from expected as e left join actual as a on e.name = a.name
where a.value is null or abs(a.value - e.value) >= 0.05
