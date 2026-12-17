-- Pit-lane time vs that race's median removes differences in pit-lane length between circuits.
with p as (
    select *, pit_lane_s - median(pit_lane_s) over (partition by race_key) as delta_s
    from {{ ref('stg_pit_stops') }} where pit_lane_s between 10 and 60
)
select year, constructor_id, any_value(c.name) as constructor_name, any_value(c.color) as color, count(*) as stops,
       median(delta_s) as median_delta_s, quantile_cont(delta_s, 0.1) as p10_delta_s,
       count(*) filter (where delta_s > 3) as slow_stops
from p left join {{ ref('stg_constructors') }} c using (constructor_id)
group by 1, 2
