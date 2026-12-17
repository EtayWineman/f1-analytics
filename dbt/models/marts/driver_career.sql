select driver_id, any_value(driver_name) as driver_name, any_value(driver_code) as driver_code, any_value(nationality) as nationality,
    min(year) as first_season, max(year) as last_season, count(*) as seasons,
    sum(starts) as starts, sum(wins) as wins, sum(podiums) as podiums, sum(poles) as poles, sum(championship_points) as points,
    count(*) filter (where championship_position = 1) as titles,
    sum(dnfs) as dnfs, sum(mechanical_dnfs) as mechanical_dnfs,
    sum(quali_h2h_won) as quali_h2h_won, sum(quali_h2h_n) as quali_h2h_n,
    sum(race_h2h_won) as race_h2h_won, sum(race_h2h_n) as race_h2h_n,
    round(sum(wins) * 100.0 / nullif(sum(starts), 0), 1) as win_pct,
    arg_max(team_color, year) as team_color, arg_max(teams, year) as last_team
from {{ ref('driver_season') }} group by 1
