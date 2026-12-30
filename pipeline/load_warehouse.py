"""Load every Parquet table in the lake into DuckDB's `raw` schema (full refresh, takes seconds)."""
from __future__ import annotations

import json
import duckdb

from config import LAKE, WAREHOUSE

# FastF1 tables may not exist yet (first run, or no network): create them empty so dbt always builds.
FASTF1_EMPTY = {
    "laps": "year INT, round INT, session VARCHAR, driver VARCHAR, driver_number VARCHAR, team VARCHAR, lap_number DOUBLE, lap_time_s DOUBLE, "
            "s1_s DOUBLE, s2_s DOUBLE, s3_s DOUBLE, speed_i1 DOUBLE, speed_i2 DOUBLE, speed_fl DOUBLE, speed_st DOUBLE, compound VARCHAR, "
            "tyre_life DOUBLE, fresh_tyre BOOLEAN, stint DOUBLE, pit_in BOOLEAN, pit_out BOOLEAN, track_status VARCHAR, position DOUBLE, "
            "is_accurate BOOLEAN, deleted BOOLEAN, lap_start_s DOUBLE",
    "results": "year INT, round INT, session VARCHAR, driver VARCHAR, driver_number VARCHAR, full_name VARCHAR, team VARCHAR, team_color VARCHAR, "
               "position DOUBLE, grid DOUBLE, status VARCHAR, points DOUBLE, q1_s DOUBLE, q2_s DOUBLE, q3_s DOUBLE, time_s DOUBLE",
    "weather": "year INT, round INT, session VARCHAR, air_temp_c DOUBLE, track_temp_c DOUBLE, track_temp_max_c DOUBLE, humidity DOUBLE, rainfall BOOLEAN, wind_speed DOUBLE",
    "telemetry": "year INT, round INT, session VARCHAR, driver VARCHAR, lap_time_s DOUBLE, distance_m DOUBLE, speed DOUBLE, throttle DOUBLE, rpm DOUBLE, "
                 "x DOUBLE, y DOUBLE, gear TINYINT, brake BOOLEAN, drs BOOLEAN, time_s DOUBLE",
    "messages": "year INT, round INT, session VARCHAR, t_s DOUBLE, category VARCHAR, flag VARCHAR, scope VARCHAR, driver_number DOUBLE, lap_number DOUBLE, message VARCHAR",
    "pits": "year INT, round INT, session VARCHAR, t_s DOUBLE, driver_number DOUBLE, lap_number DOUBLE, lane_s DOUBLE, stop_s DOUBLE",
}


# Telemetry is most of the file the app downloads. Single precision and whole pedal/rpm/position steps are all the feed has.
SLIM = {"telemetry": """* replace (distance_m::float as distance_m, round(speed, 1)::float as speed, round(throttle)::float as throttle, round(rpm)::float as rpm,
                          round(x)::float as x, round(y)::float as y, round(time_s, 3)::float as time_s)"""}
SORT = {"telemetry": " order by year, round, session, driver, distance_m"}


def run() -> dict:
    con = duckdb.connect(str(WAREHOUSE))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    counts = {}
    for p in sorted((LAKE / "f1db").glob("*.parquet")):
        name = "f1db_" + p.stem
        con.execute(f"CREATE OR REPLACE TABLE raw.{name} AS SELECT * FROM read_parquet('{p.as_posix()}')")
        counts[name] = con.execute(f"SELECT count(*) FROM raw.{name}").fetchone()[0]
    for t, schema in FASTF1_EMPTY.items():
        files = sorted((LAKE / "fastf1" / t).glob("*.parquet"))
        name = "ff1_" + t
        if files:
            con.execute(f"CREATE OR REPLACE TABLE raw.{name} AS SELECT {SLIM.get(t, '*')} "
                        f"FROM read_parquet('{(LAKE / 'fastf1' / t).as_posix()}/*.parquet', union_by_name=true){SORT.get(t, '')}")
        else:
            con.execute(f"CREATE OR REPLACE TABLE raw.{name} ({schema})")
        counts[name] = con.execute(f"SELECT count(*) FROM raw.{name}").fetchone()[0]
    meta = {"f1db": json.loads((LAKE / "f1db" / "_meta.json").read_text()).get("commit") if (LAKE / "f1db" / "_meta.json").exists() else None}
    con.execute("CREATE OR REPLACE TABLE raw.pipeline_meta AS SELECT now() AS built_at, ? AS f1db_commit", [meta["f1db"]])
    con.close()
    return counts


if __name__ == "__main__":
    for k, v in run().items():
        print(f"{k:45s} {v:>10,}")
