-- Grand Prix and sprint results in one table. session = 'R' (race) or 'S' (sprint).
with r as (
    select *, 'R' as session from {{ source('raw', 'f1db_race_results') }}
    union all by name
    select *, 'S' as session from {{ source('raw', 'f1db_sprint_race_results') }}
)
select
    year, round, year * 100 + round as race_key, session,
    driverId as driver_id, constructorId as constructor_id, engineManufacturerId as engine_id,
    try_cast(driverNumber as int) as car_number,
    position as position_text,
    try_cast(position as int) as position,
    try_cast(gridPosition as int) as grid,
    try_cast(laps as int) as laps,
    coalesce(try_cast(points as double), 0) as points,
    {{ lap_seconds('time') }} as race_time_s,
    reasonRetired as reason_retired,
    try_cast(position as int) is not null as classified,
    reasonRetired is not null as dnf,
    {{ is_mechanical('reasonRetired') }} as mechanical_dnf
from r
