select 'trips_hourly' as model, count(*) as copies
from {{ ref('stg_trips_hourly') }} group by trip_date, trip_hour, company, area having count(*) > 1
union all
select 'trips_by_region', count(*)
from {{ ref('stg_trips_by_region') }} group by trip_date, service, region having count(*) > 1
