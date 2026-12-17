-- Every driver against every teammate at every Grand Prix (both directions, so filter on driver_id).
with q as (select * from {{ ref('stg_qualifying') }}),
r as (select * from {{ ref('stg_results') }} where session = 'R'),
pairs as (
    select a.year, a.round, a.race_key, a.constructor_id, a.driver_id, b.driver_id as teammate_id,
           a.position as pos, b.position as tm_pos, a.classified and b.classified as both_classified,
           a.points, b.points as tm_points
    from r a join r b on a.race_key = b.race_key and a.constructor_id = b.constructor_id and a.driver_id <> b.driver_id
)
select p.*,
    case when qa.position is not null and qb.position is not null then qa.position < qb.position end as quali_ahead,
    case when p.both_classified then p.pos < p.tm_pos end as race_ahead,
    -- lap-time gap in the deepest session both drivers reached; outliers (rain, red flags) above 3% dropped
    case
      when least(qa.deepest_session, qb.deepest_session) = 3 then (qa.q3_s - qb.q3_s) / qb.q3_s * 100
      when least(qa.deepest_session, qb.deepest_session) = 2 then (qa.q2_s - qb.q2_s) / qb.q2_s * 100
      when least(qa.deepest_session, qb.deepest_session) = 1 then (qa.q1_s - qb.q1_s) / qb.q1_s * 100
      else (qa.best_s - qb.best_s) / qb.best_s * 100
    end as quali_gap_raw
from pairs p
left join q qa on qa.race_key = p.race_key and qa.driver_id = p.driver_id
left join q qb on qb.race_key = p.race_key and qb.driver_id = p.teammate_id
