-- FastF1 era: each driver's race pace (median clean lap) and lap-to-lap consistency.
with l as (select * from {{ ref('stg_ff1_laps') }} where session = 'R' and clean_lap),
d as (
    select year, round, race_key, driver, any_value(team) as team, count(*) as clean_laps,
           median(lap_time_s) as med_s, stddev_samp(lap_time_s) as sd_s
    from l
    where lap_time_s < 1.07 * (select median(lap_time_s) from l l2 where l2.race_key = l.race_key and l2.driver = l.driver)
    group by 1, 2, 3, 4
),
ref as (select race_key, max(clean_laps) as max_laps from d group by 1)
select d.*, (d.med_s - min(d.med_s) filter (where d.clean_laps >= 0.5 * ref.max_laps) over (partition by d.race_key))
            / min(d.med_s) filter (where d.clean_laps >= 0.5 * ref.max_laps) over (partition by d.race_key) * 100 as pace_gap_pct,
       d.sd_s / d.med_s * 100 as cv_pct, d.clean_laps >= 0.5 * ref.max_laps as representative
from d join ref using (race_key)
