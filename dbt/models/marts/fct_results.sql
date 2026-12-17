-- One row per driver per race or sprint, with names, colours and flags the app uses everywhere.
with q as (select race_key, driver_id, constructor_id, position as quali_position from {{ ref('stg_qualifying') }})
select
    r.*, rc.race_date, rc.race_slug, rc.official_name, rc.circuit_id, rc.circuit_type,
    d.name as driver_name, d.abbreviation as driver_code, d.nationality,
    c.name as constructor_name, c.color as constructor_color,
    q.quali_position,
    r.position = 1 as is_win, r.position <= 3 as is_podium,
    (r.session = 'R' and q.quali_position = 1) as is_pole
from {{ ref('stg_results') }} r
join {{ ref('stg_races') }} rc using (race_key)
left join {{ ref('stg_drivers') }} d using (driver_id)
left join {{ ref('stg_constructors') }} c using (constructor_id)
left join q on q.race_key = r.race_key and q.driver_id = r.driver_id and q.constructor_id = r.constructor_id
