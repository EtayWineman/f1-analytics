-- FastF1 laps (2018+). clean_lap: a timed racing lap, not in/out of the pits, under green flag, not deleted.
select *,
    year * 100 + round as race_key,
    lap_time_s is not null and not pit_in and not pit_out and coalesce(track_status, '1') = '1'
        and not coalesce(deleted, false) and coalesce(is_accurate, true) and lap_number > 1 as clean_lap
from {{ source('raw', 'ff1_laps') }}
