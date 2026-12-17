{% for n in [1, 2, 3, 4] %}
select year, round, year * 100 + round as race_key, 'FP{{ n }}' as session,
       driverId as driver_id, constructorId as constructor_id,
       try_cast(position as int) as position, {{ lap_seconds('time') }} as best_s, try_cast(laps as int) as laps
from {{ source('raw', 'f1db_free_practice_' ~ n ~ '_results') }}
{% if not loop.last %}union all{% endif %}
{% endfor %}
