select d.id as driver_id, d.name, d.firstName as first_name, d.lastName as last_name, d.abbreviation,
       try_cast(d.permanentNumber as int) as permanent_number, try_cast(d.dateOfBirth as date) as date_of_birth,
       try_cast(d.dateOfDeath as date) as date_of_death, d.placeOfBirth as place_of_birth,
       d.nationalityCountryId as nationality_id, c.name as nationality, c.alpha2Code as nationality_code
from {{ source('raw', 'f1db_drivers') }} d
left join {{ source('raw', 'f1db_countries') }} c on c.id = d.nationalityCountryId
