select
    year, round, year * 100 + round as race_key,
    driverId as driver_id, constructorId as constructor_id,
    try_cast(stop as int) as stop, try_cast(lap as int) as lap,
    {{ lap_seconds('time') }} as pit_lane_s
from {{ source('raw', 'f1db_pit_stops') }}
