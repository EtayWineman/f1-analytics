with res as (select * from {{ ref('fct_results') }}),
gp as (
    select year, driver_id,
        count(*) filter (where session = 'R') as starts,
        count(*) filter (where session = 'R' and is_win) as wins,
        count(*) filter (where session = 'R' and is_podium) as podiums,
        count(*) filter (where is_pole) as poles,
        count(*) filter (where session = 'R' and points > 0) as points_finishes,
        count(*) filter (where session = 'R' and dnf) as dnfs,
        count(*) filter (where session = 'R' and mechanical_dnf) as mechanical_dnfs,
        count(*) filter (where session = 'S' and is_win) as sprint_wins,
        avg(position) filter (where session = 'R' and classified) as avg_finish,
        avg(grid) filter (where session = 'R' and grid > 0) as avg_grid,
        avg(grid - position) filter (where session = 'R' and classified and grid > 0) as avg_places_gained,
        sum(points) as points_scored,
        string_agg(distinct constructor_name, ' / ') as teams,
        arg_max(constructor_id, race_key) as last_constructor_id
    from res group by 1, 2
),
h2h as (
    select year, driver_id,
        count(*) filter (where quali_ahead) as quali_h2h_won, count(quali_ahead) as quali_h2h_n,
        count(*) filter (where race_ahead) as race_h2h_won, count(race_ahead) as race_h2h_n,
        median(quali_gap_raw) filter (where abs(quali_gap_raw) < 3) as median_quali_gap_to_teammate_pct
    from {{ ref('teammate_h2h') }} group by 1, 2
),
champ as (select year, driverId as driver_id, try_cast(position as int) as championship_position, try_cast(points as double) as championship_points
          from {{ source('raw', 'f1db_season_driver_standings') }})
select gp.*, d.name as driver_name, d.abbreviation as driver_code, d.nationality,
       c.color as team_color, h2h.quali_h2h_won, h2h.quali_h2h_n, h2h.race_h2h_won, h2h.race_h2h_n,
       h2h.median_quali_gap_to_teammate_pct, champ.championship_position, coalesce(champ.championship_points, gp.points_scored) as championship_points
from gp
left join h2h using (year, driver_id)
left join champ using (year, driver_id)
left join {{ ref('stg_drivers') }} d using (driver_id)
left join {{ ref('stg_constructors') }} c on c.constructor_id = gp.last_constructor_id
