-- The headline numbers in the README. If the data changes, this fails until the README is updated.
with expected(name, value) as (
    values ('zone', -3.6), ('elsewhere', 4.9), ('uber zone', -7.9), ('lyft zone', 9.2), ('zone with taxis', 1.6),
        ('11pm to 5am', -8.1), ('5am to 7pm', -1.8)
),
actual as (
    select case when company = 'Both' and area = 'Fee zone' then 'zone' when company = 'Both' then 'elsewhere'
        when area = 'Fee zone' then lower(company) || ' zone' end as name, trips_change_pct as value
    from {{ ref('year_comparison') }} where trip_year = 2025
    union all
    select 'zone with taxis', change_pct from {{ ref('region_by_year') }}
    where trip_year = 2025 and region = 'Fee zone' and service_group = 'All three'
    union all
    select time_of_day, change_pct from {{ ref('time_of_day') }} where trip_year = 2025
)
select e.name, e.value as expected, a.value as actual
from expected as e left join actual as a on e.name = a.name
where a.value is null or abs(a.value - e.value) >= 0.05
