select constructor_id, any_value(constructor_name) as constructor_name, arg_max(color, year) as color,
    min(year) as first_season, max(year) as last_season, count(*) as seasons, sum(races) as races,
    sum(wins) as wins, sum(podiums) as podiums, sum(poles) as poles, sum(one_twos) as one_twos,
    sum(championship_points) as points, count(*) filter (where championship_position = 1) as titles
from {{ ref('constructor_season') }} group by 1
