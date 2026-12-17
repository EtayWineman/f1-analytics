-- Tyre degradation per stint: slope of fuel-corrected lap time against tyre age (seconds lost per lap of wear).
-- Fuel correction: cars gain about 0.03 s per lap as fuel burns, so that is added back.
with l as (
    select *, lap_time_s + 0.03 * lap_number as corr_s from {{ ref('stg_ff1_laps') }}
    where session = 'R' and clean_lap and compound in ('SOFT', 'MEDIUM', 'HARD')
),
s as (
    select year, round, race_key, driver, any_value(team) as team, stint, any_value(compound) as compound,
           count(*) as laps, min(tyre_life) as start_age, regr_slope(corr_s, tyre_life) as deg_s_per_lap, median(lap_time_s) as med_s
    from l
    where corr_s < 1.04 * (select median(corr_s) from l l2 where l2.race_key = l.race_key and l2.driver = l.driver and l2.stint = l.stint)
    group by 1, 2, 3, 4, 6
)
select * from s where laps >= 8
