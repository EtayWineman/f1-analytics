-- Known fact check: Red Bull finished third in the 2026 Constructors' Championship, one point ahead of McLaren.
select * from (
  select max(championship_points) filter (where constructor_id = 'red-bull') - max(championship_points) filter (where constructor_id = 'mclaren') as margin,
         max(championship_position) filter (where constructor_id = 'red-bull') as pos
  from {{ ref('constructor_season') }} where year = 2026
) where margin <> 1 or pos <> 3
