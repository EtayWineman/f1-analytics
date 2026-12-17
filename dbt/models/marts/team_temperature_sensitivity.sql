-- Which cars like it hot? Per team and season: the slope of race-pace gap (% to the fastest car) against
-- track temperature, dry races only. Positive = the car falls further behind as the track heats up.
with p as (
    select p.year, p.race_key, p.team, min(p.pace_gap_pct) as team_gap_pct
    from {{ ref('race_pace') }} p where p.representative group by 1, 2, 3
),
x as (select p.*, w.track_temp_c from p join {{ ref('race_weather') }} w using (race_key) where not w.wet_race)
select year, team, count(*) as races, avg(team_gap_pct) as avg_gap_pct,
       regr_slope(team_gap_pct, track_temp_c) * 10 as gap_change_per_10c, corr(team_gap_pct, track_temp_c) as correlation,
       min(track_temp_c) as min_track_c, max(track_temp_c) as max_track_c
from x group by 1, 2
having count(*) >= 6
