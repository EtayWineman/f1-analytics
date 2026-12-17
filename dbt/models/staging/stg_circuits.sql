select c.id as circuit_id, c.name, c.fullName as full_name, c.type as circuit_type, c.placeName as place,
       k.name as country, try_cast(c.latitude as double) as lat, try_cast(c.longitude as double) as lon,
       try_cast(c.length as double) as length_km, try_cast(c.turns as int) as turns
from {{ source('raw', 'f1db_circuits') }} c
left join {{ source('raw', 'f1db_countries') }} k on k.id = c.countryId
