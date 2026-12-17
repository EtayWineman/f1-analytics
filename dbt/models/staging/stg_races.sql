select
    year, round, race_slug, id as race_id,
    try_cast(date as date) as race_date,
    grandPrixId as grand_prix_id, officialName as official_name,
    circuitId as circuit_id, circuitType as circuit_type,
    try_cast(courseLength as double) as course_length_km, try_cast(turns as int) as turns,
    try_cast(laps as int) as laps, try_cast(distance as double) as distance_km,
    sprintRaceDate is not null as has_sprint,
    year * 100 + round as race_key
from {{ source('raw', 'f1db_races') }}
