-- The champion in each finished season must have the most championship points.
with s as (select * from {{ ref('driver_season') }} where championship_position is not null)
select year from s group by year
having max(championship_points) > max(championship_points) filter (where championship_position = 1)
