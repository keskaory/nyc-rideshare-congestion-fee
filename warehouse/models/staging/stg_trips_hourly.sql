select
    cast(trip_date as date) as trip_date,
    cast(trip_hour as integer) as trip_hour,
    company,
    area,
    cast(trips as bigint) as trips,
    cast(trips_with_wait as bigint) as trips_with_wait,
    cast(trips_with_fare as bigint) as trips_with_fare,
    wait_minutes,
    rider_total,
    base_passenger_fare as base_fare,
    driver_pay
from {{ source('spark', 'trips_hourly') }}
