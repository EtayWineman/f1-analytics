-- Qualifying car profile per team and race: top speed (speed trap) and each sector vs the session's best.
with l as (select * from {{ ref('stg_ff1_laps') }} where session = 'Q' and lap_time_s is not null and not coalesce(deleted, false)),
t as (
    select year, round, race_key, team, max(speed_st) as top_speed, min(s1_s) as s1, min(s2_s) as s2, min(s3_s) as s3, min(lap_time_s) as best_lap
    from l group by 1, 2, 3, 4
)
select t.*,
    t.top_speed - max(t.top_speed) over w as top_speed_delta,
    (t.s1 - min(t.s1) over w) / min(t.s1) over w * 100 as s1_gap_pct,
    (t.s2 - min(t.s2) over w) / min(t.s2) over w * 100 as s2_gap_pct,
    (t.s3 - min(t.s3) over w) / min(t.s3) over w * 100 as s3_gap_pct,
    (t.best_lap - min(t.best_lap) over w) / min(t.best_lap) over w * 100 as lap_gap_pct
from t window w as (partition by race_key)
