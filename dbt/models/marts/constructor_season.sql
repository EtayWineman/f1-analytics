with res as (select * from {{ ref('fct_results') }}),
agg as (
    select year, constructor_id, any_value(constructor_name) as constructor_name, any_value(constructor_color) as color,
        count(distinct race_key) filter (where session = 'R') as races,
        count(*) filter (where session = 'R') as starts,
        count(*) filter (where session = 'R' and is_win) as wins,
        count(*) filter (where session = 'R' and is_podium) as podiums,
        count(*) filter (where is_pole) as poles,
        count(*) filter (where session = 'R' and dnf) as dnfs,
        count(*) filter (where session = 'R' and mechanical_dnf) as mechanical_dnfs,
        sum(points) as points_scored,
        string_agg(distinct driver_name, ', ') as drivers,
        arg_max(engine_id, race_key) as engine_id
    from res group by 1, 2
),
one_two as (
    select year, constructor_id, count(*) as one_twos from (
        select year, race_key, constructor_id from res where session = 'R' and position in (1, 2)
        group by 1, 2, 3 having count(*) = 2) group by 1, 2
),
qg as (select year, constructor_id, median(gap_to_pole_pct) filter (where gap_to_pole_pct < 3) as median_quali_gap_pct
       from {{ ref('quali_gap_by_race') }} group by 1, 2),
-- early seasons classify each constructor-engine pair separately: keep the team's best-placed entry
champ as (select year, constructorId as constructor_id, min(try_cast(position as int)) as championship_position,
                 arg_min(try_cast(points as double), try_cast(position as int)) as championship_points
          from {{ source('raw', 'f1db_season_constructor_standings') }} group by 1, 2)
select agg.*, coalesce(one_two.one_twos, 0) as one_twos, qg.median_quali_gap_pct,
       round(agg.mechanical_dnfs * 100.0 / nullif(agg.starts, 0), 1) as mechanical_dnf_pct,
       champ.championship_position, coalesce(champ.championship_points, agg.points_scored) as championship_points,
       e.name as engine
from agg
left join one_two using (year, constructor_id)
left join qg using (year, constructor_id)
left join champ using (year, constructor_id)
left join {{ source('raw', 'f1db_engine_manufacturers') }} e on e.id = agg.engine_id
