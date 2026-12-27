select
    cast(month_start as date) as month_start,
    cast(pickup_zone_id as integer) as zone_id,
    zone,
    borough,
    cast(in_fee_zone as boolean) as in_fee_zone,
    company,
    cast(trips as bigint) as trips
from {{ source('spark', 'trips_by_pickup_zone') }}
