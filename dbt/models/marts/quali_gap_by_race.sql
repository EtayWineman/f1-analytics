-- Best car of each team vs the fastest time, in the deepest qualifying session that team reached.
with q as (select * from {{ ref('stg_qualifying') }}),
field as (select race_key, min(q1_s) as b1, min(q2_s) as b2, min(q3_s) as b3, min(best_s) as b0 from q group by 1),
team as (
    select race_key, year, round, constructor_id, max(deepest_session) as s,
           min(q1_s) as t1, min(q2_s) as t2, min(q3_s) as t3, min(best_s) as t0, min(position) as best_position
    from q group by 1, 2, 3, 4
)
select t.year, t.round, t.race_key, t.constructor_id, c.name as constructor_name, c.color, t.best_position,
    case t.s when 3 then (t.t3 - f.b3) / f.b3 when 2 then (t.t2 - f.b2) / f.b2 when 1 then (t.t1 - f.b1) / f.b1
             else (t.t0 - f.b0) / f.b0 end * 100 as gap_to_pole_pct
from team t join field f using (race_key)
left join {{ ref('stg_constructors') }} c using (constructor_id)
