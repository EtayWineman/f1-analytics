select r.year, r.engine_id, e.name as engine, count(*) as starts, count(*) filter (where mechanical_dnf) as mechanical_dnfs,
       round(count(*) filter (where mechanical_dnf) * 100.0 / count(*), 1) as mechanical_dnf_pct,
       string_agg(distinct c.name, ', ') as teams
from {{ ref('stg_results') }} r
left join {{ source('raw', 'f1db_engine_manufacturers') }} e on e.id = r.engine_id
left join {{ ref('stg_constructors') }} c using (constructor_id)
where r.session = 'R' group by 1, 2, 3
