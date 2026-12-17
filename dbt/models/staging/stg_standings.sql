select year, round, year * 100 + round as race_key, 'driver' as kind, driverId as entity_id,
       try_cast(position as int) as position, try_cast(points as double) as points
from {{ source('raw', 'f1db_driver_standings') }}
union all
select year, round, year * 100 + round, 'constructor', constructorId,
       try_cast(position as int), try_cast(points as double)
from {{ source('raw', 'f1db_constructor_standings') }}
