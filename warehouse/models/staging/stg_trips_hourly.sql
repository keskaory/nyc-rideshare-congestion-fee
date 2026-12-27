select
    cast(trip_date as date) as trip_date,
    cast(trip_hour as integer) as trip_hour,
    company,
    area,
    cast(trips as bigint) as trips,
    cast(trips_with_wait as bigint) as trips_with_wait,
    cast(trips_with_fare as bigint) as trips_with_fare,
    cast(wait_minutes as double) as wait_minutes,
    cast(rider_total as double) as rider_total,
    cast(base_passenger_fare as double) as base_fare,
    cast(driver_pay as double) as driver_pay
from {{ source('spark', 'trips_hourly') }}
