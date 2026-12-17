select
    year, round, year * 100 + round as race_key,
    driverId as driver_id, constructorId as constructor_id, engineManufacturerId as engine_id,
    try_cast(position as int) as position,
    {{ lap_seconds('q1') }} as q1_s, {{ lap_seconds('q2') }} as q2_s, {{ lap_seconds('q3') }} as q3_s,
    {{ lap_seconds('time') }} as time_s,
    -- deepest knockout session reached (single-session formats count as 1)
    case when q3 is not null then 3 when q2 is not null then 2 when q1 is not null then 1 else 0 end as deepest_session,
    coalesce({{ lap_seconds('time') }}, least({{ lap_seconds('q1') }}, {{ lap_seconds('q2') }}, {{ lap_seconds('q3') }})) as best_s
from {{ source('raw', 'f1db_qualifying_results') }}
