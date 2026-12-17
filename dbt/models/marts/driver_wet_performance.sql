-- Wet vs dry: how often a driver beats his teammate, and how many places he makes up, in wet and dry races.
with h as (
    select h.*, w.wet_race from {{ ref('teammate_h2h') }} h join {{ ref('race_weather') }} w using (race_key)
),
f as (
    select f.driver_id, f.grid - f.position as gained, w.wet_race
    from {{ ref('fct_results') }} f join {{ ref('race_weather') }} w using (race_key)
    where f.session = 'R' and f.classified and f.grid > 0
),
hh as (
    select driver_id, wet_race, count(*) as races,
           avg(case when race_ahead then 1.0 when not race_ahead then 0.0 end) as beat_teammate_rate,
           avg(case when quali_ahead then 1.0 when not quali_ahead then 0.0 end) as outqualified_rate
    from h group by 1, 2
),
ff as (select driver_id, wet_race, avg(gained) as avg_places_gained from f group by 1, 2)
select d.driver_id, s.name as driver_name, s.abbreviation as driver_code,
       d.races as wet_races, d.beat_teammate_rate as wet_beat_rate, dw.avg_places_gained as wet_places_gained,
       y.races as dry_races, y.beat_teammate_rate as dry_beat_rate, dy.avg_places_gained as dry_places_gained,
       d.beat_teammate_rate - y.beat_teammate_rate as wet_edge
from hh d
join hh y on y.driver_id = d.driver_id and not y.wet_race
left join ff dw on dw.driver_id = d.driver_id and dw.wet_race
left join ff dy on dy.driver_id = d.driver_id and not dy.wet_race
left join {{ ref('stg_drivers') }} s on s.driver_id = d.driver_id
where d.wet_race
