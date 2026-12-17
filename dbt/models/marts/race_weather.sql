-- Conditions at each Grand Prix (FastF1 era). A race counts as wet when at least 10% of laps were run
-- on intermediate or full wet tyres (a few drops of rain registered by the sensor is not enough).
with w as (select * from {{ source('raw', 'ff1_weather') }} where session = 'R'),
tyres as (
    select year, round, count(*) as laps,
           avg(case when compound in ('INTERMEDIATE', 'WET') then 1.0 else 0.0 end) as wet_tyre_share
    from {{ source('raw', 'ff1_laps') }} where session = 'R' group by 1, 2
)
select w.year, w.round, w.year * 100 + w.round as race_key, w.air_temp_c, w.track_temp_c, w.track_temp_max_c,
       w.humidity, w.wind_speed, w.rainfall as rain_recorded, coalesce(t.wet_tyre_share, 0) as wet_tyre_share,
       coalesce(t.wet_tyre_share, 0) >= 0.10 as wet_race
from w left join tyres t using (year, round)
