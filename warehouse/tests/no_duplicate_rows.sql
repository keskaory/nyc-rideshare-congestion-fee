select 'trips_hourly' as model, count(*) as copies
from {{ ref('stg_trips_hourly') }} group by trip_date, trip_hour, company, area having count(*) > 1
union all
select 'trips_by_region', count(*)
from {{ ref('stg_trips_by_region') }} group by trip_date, service, region having count(*) > 1
union all
select 'year_comparison', count(*)
from {{ ref('year_comparison') }} group by area, company, trip_year having count(*) > 1
union all
select 'region_by_year', count(*)
from {{ ref('region_by_year') }} group by region, service_group, trip_year having count(*) > 1
union all
select 'monthly_trips', count(*)
from {{ ref('monthly_trips') }} group by month_start, region, service having count(*) > 1
union all
select 'trips_by_time_of_day', count(*)
from {{ ref('trips_by_time_of_day') }} as t group by t.time_of_day, t.trip_year having count(*) > 1
