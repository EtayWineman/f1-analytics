-- Practice long runs (FastF1 era): runs of 5+ representative laps on one set of tyres in FP1-FP3.
-- Push laps (within 2% of the session best) and cool-down laps (over 12% off) are dropped, as are laps
-- more than 1.5 s off the run's median (traffic, mistakes). Long runs are the closest practice gets to race pace.
with l as (
    select * from {{ ref('stg_ff1_laps') }}
    where session in ('FP1', 'FP2', 'FP3') and clean_lap and compound in ('SOFT', 'MEDIUM', 'HARD')
),
best as (select race_key, session, min(lap_time_s) as b from l group by 1, 2),
x as (
    select l.*, median(l.lap_time_s) over (partition by l.race_key, l.session, l.driver, l.stint) as run_med
    from l join best using (race_key, session)
    where l.lap_time_s between 1.02 * best.b and 1.12 * best.b
)
select year, round, race_key, session, driver, any_value(team) as team, stint, any_value(compound) as compound,
       count(*) as laps, min(tyre_life) as start_age, median(lap_time_s) as med_s, avg(lap_time_s) as avg_s,
       regr_slope(lap_time_s, tyre_life) as deg_s_per_lap
from x
where lap_time_s <= run_med + 1.5
group by 1, 2, 3, 4, 5, 7
having count(*) >= 5
