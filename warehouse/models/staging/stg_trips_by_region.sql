select
    cast(trip_date as date) as trip_date,
    service,
    region,
    cast(trips as bigint) as trips,
    cast(app_fare_trips as bigint) as app_fare_trips
from {{ source('spark', 'trips_by_region') }}
