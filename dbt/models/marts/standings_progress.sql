select s.year, s.round, s.race_key, s.kind, s.entity_id, s.position, s.points,
       coalesce(d.name, c.name) as name, coalesce(dc.color, c.color) as color, r.race_slug, r.race_date
from {{ ref('stg_standings') }} s
join {{ ref('stg_races') }} r using (race_key)
left join {{ ref('stg_drivers') }} d on s.kind = 'driver' and d.driver_id = s.entity_id
left join {{ ref('driver_season') }} ds on s.kind = 'driver' and ds.driver_id = s.entity_id and ds.year = s.year
left join {{ ref('stg_constructors') }} dc on dc.constructor_id = ds.last_constructor_id
left join {{ ref('stg_constructors') }} c on s.kind = 'constructor' and c.constructor_id = s.entity_id
