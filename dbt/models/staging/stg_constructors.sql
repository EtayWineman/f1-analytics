select k.id as constructor_id, k.name, k.fullName as full_name, k.countryId as country_id, c.name as country,
       coalesce(col.color, '#8C8C94') as color
from {{ source('raw', 'f1db_constructors') }} k
left join {{ source('raw', 'f1db_countries') }} c on c.id = k.countryId
left join {{ ref('constructor_colors') }} col on col.constructor_id = k.id
