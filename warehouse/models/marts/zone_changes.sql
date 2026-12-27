-- Change in Uber and Lyft pickups by zone, for zones busy enough to compare.
with zones as (
    select
        zone_id,
        zone,
        borough,
        in_fee_zone,
        sum(case when extract(year from month_start) = 2024 then trips end) as trips_2024,
        sum(case when extract(year from month_start) = 2025 then trips end) as trips_2025
    from {{ ref('stg_pickup_zones') }}
    group by all
)

select
    *,
    100 * (trips_2025 / trips_2024 - 1) as change_pct,
    rank() over (order by trips_2025 / trips_2024) as biggest_drop_rank
from zones
where trips_2024 >= 500000
