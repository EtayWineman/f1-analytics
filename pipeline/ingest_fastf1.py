"""Incremental FastF1 ingestion (2018 onwards): laps, session results, weather and fastest-lap telemetry.
Practice sessions (FP1-FP3) are loaded for laps and weather only (long-run pace); telemetry is Q and R only.

Each run loads only sessions that are finished and not yet in the manifest, up to --max-sessions,
so the first backfill spreads over several scheduled runs and later runs pick up the newest race.
Output: data/lake/fastf1/<table>/<year>_<round>_<session>.parquet plus _manifest.parquet.
"""
from __future__ import annotations

import argparse
import logging
import time
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from config import FASTF1_CACHE, FASTF1_FIRST_SEASON, FASTF1_SESSIONS, LAKE, SESSION_NAMES, TELEMETRY_STEP_M

OUT = LAKE / "fastf1"
MANIFEST = OUT / "_manifest.parquet"
log = logging.getLogger("fastf1-ingest")


def secs(td) -> float | None:
    return None if pd.isna(td) else td.total_seconds()


def manifest() -> pd.DataFrame:
    if MANIFEST.exists():
        return pd.read_parquet(MANIFEST)
    return pd.DataFrame(columns=["year", "round", "session", "status", "loaded_at", "laps"])


def pending(now: datetime, years: list[int]) -> list[tuple[int, int, str, str]]:
    """Finished sessions (year, round, session, event name) that the manifest does not hold yet."""
    import fastf1
    done = {(int(r.year), int(r.round), r.session) for r in manifest().itertuples() if r.status == "ok"}
    todo = []
    for year in years:
        try:
            sched = fastf1.get_event_schedule(year, include_testing=False)
        except Exception as e:  # schedule not published yet
            log.warning("no schedule for %s: %s", year, e)
            continue
        for ev in sched.itertuples():
            names = [getattr(ev, f"Session{i}", "") for i in range(1, 6)]
            for s in FASTF1_SESSIONS:
                full = SESSION_NAMES[s]
                if full not in names:
                    continue
                when = getattr(ev, f"Session{names.index(full) + 1}DateUtc")
                if pd.isna(when) or when.tz_localize(timezone.utc) > now - timedelta(hours=3):
                    continue
                if (year, int(ev.RoundNumber), s) not in done:
                    todo.append((year, int(ev.RoundNumber), s, ev.EventName))
    return todo


def laps_table(session, key: dict) -> pd.DataFrame:
    L = session.laps
    if L is None or L.empty:
        return pd.DataFrame()
    out = pd.DataFrame({
        "driver": L["Driver"], "driver_number": L["DriverNumber"].astype(str), "team": L["Team"],
        "lap_number": L["LapNumber"], "lap_time_s": L["LapTime"].map(secs),
        "s1_s": L["Sector1Time"].map(secs), "s2_s": L["Sector2Time"].map(secs), "s3_s": L["Sector3Time"].map(secs),
        "speed_i1": L["SpeedI1"], "speed_i2": L["SpeedI2"], "speed_fl": L["SpeedFL"], "speed_st": L["SpeedST"],
        "compound": L["Compound"], "tyre_life": L["TyreLife"], "fresh_tyre": L["FreshTyre"], "stint": L["Stint"],
        "pit_in": L["PitInTime"].notna(), "pit_out": L["PitOutTime"].notna(), "track_status": L["TrackStatus"].astype(str),
        "position": L["Position"], "is_accurate": L["IsAccurate"], "deleted": L.get("Deleted", pd.Series(False, index=L.index)),
        "lap_start_s": L["LapStartTime"].map(secs),
    })
    for k, v in key.items():
        out.insert(0, k, v)
    return out


def results_table(session, key: dict) -> pd.DataFrame:
    R = session.results
    if R is None or R.empty:
        return pd.DataFrame()
    out = pd.DataFrame({
        "driver": R["Abbreviation"], "driver_number": R["DriverNumber"].astype(str), "full_name": R["FullName"],
        "team": R["TeamName"], "team_color": "#" + R["TeamColor"].fillna("888888").astype(str),
        "position": R["Position"], "grid": R.get("GridPosition"), "status": R.get("Status"), "points": R.get("Points"),
        "q1_s": R["Q1"].map(secs) if "Q1" in R else None, "q2_s": R["Q2"].map(secs) if "Q2" in R else None,
        "q3_s": R["Q3"].map(secs) if "Q3" in R else None, "time_s": R["Time"].map(secs) if "Time" in R else None,
    })
    for k, v in key.items():
        out.insert(0, k, v)
    return out


def weather_table(session, key: dict) -> pd.DataFrame:
    W = session.weather_data
    if W is None or W.empty:
        return pd.DataFrame()
    return pd.DataFrame([{**key, "air_temp_c": W["AirTemp"].mean(), "track_temp_c": W["TrackTemp"].mean(),
                          "track_temp_max_c": W["TrackTemp"].max(), "humidity": W["Humidity"].mean(),
                          "rainfall": bool(W["Rainfall"].any()), "wind_speed": W["WindSpeed"].mean()}])


def telemetry_table(session, key: dict) -> pd.DataFrame:
    """Each driver's fastest lap, resampled to a fixed distance grid so any two drivers line up."""
    frames = []
    for drv in session.laps["Driver"].dropna().unique():
        try:
            lap = session.laps.pick_drivers(drv).pick_fastest()
            if lap is None or pd.isna(lap["LapTime"]):
                continue
            tel = lap.get_telemetry()
            if "Distance" not in tel:
                tel = tel.add_distance()
        except Exception as e:  # missing position data for a car, etc.
            log.debug("telemetry %s %s: %s", key, drv, e)
            continue
        tel = tel.dropna(subset=["Distance"]).drop_duplicates("Distance")
        if len(tel) < 50:
            continue
        grid = np.arange(0, tel["Distance"].max(), TELEMETRY_STEP_M)
        t = tel["Time"].dt.total_seconds().to_numpy()
        d = tel["Distance"].to_numpy()
        f = pd.DataFrame({"distance_m": grid})
        for col, src in [("speed", "Speed"), ("throttle", "Throttle"), ("rpm", "RPM"), ("x", "X"), ("y", "Y")]:
            f[col] = np.interp(grid, d, tel[src].astype(float).to_numpy())
        f["gear"] = np.round(np.interp(grid, d, tel["nGear"].astype(float).to_numpy())).astype("int8")
        f["brake"] = np.interp(grid, d, tel["Brake"].astype(float).to_numpy()) > 0.5
        f["drs"] = np.interp(grid, d, tel["DRS"].astype(float).to_numpy()) >= 10
        f["time_s"] = np.interp(grid, d, t)
        f.insert(0, "lap_time_s", secs(lap["LapTime"]))
        f.insert(0, "driver", drv)
        for k, v in key.items():
            f.insert(0, k, v)
        frames.append(f)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def save(table: str, df: pd.DataFrame, key: dict, empty: bool = False):
    if df.empty and not empty:                        # empty=True records that a session was asked and had nothing
        return
    d = OUT / table
    d.mkdir(parents=True, exist_ok=True)
    df.to_parquet(d / f"{key['year']}_{key['round']:02d}_{key['session']}.parquet", index=False)


def run(max_sessions: int, years: list[int] | None, budget_min: float) -> dict:
    import fastf1
    fastf1.Cache.enable_cache(str(FASTF1_CACHE))
    now = datetime.now(timezone.utc)
    years = years or list(range(FASTF1_FIRST_SEASON, now.year + 1))
    prio = {s: i for i, s in enumerate(FASTF1_SESSIONS)}
    # newest weekend first (the latest race always gets in); within a weekend Q/S/R before practice
    todo = sorted(pending(now, years), key=lambda x: (-x[0], -x[1], prio[x[2]]))
    t0, rows, done, streak = time.time(), [], 0, 0
    for year, rnd, s, name in todo[:max_sessions]:
        if streak >= 3:
            log.warning("3 sessions in a row failed: stopping (F1 live timing needs an F1 TV login since Oct 2026)")
            break
        if (time.time() - t0) / 60 > budget_min:
            log.info("time budget reached")
            break
        key = {"year": year, "round": rnd, "session": s}
        try:
            ses = fastf1.get_session(year, rnd, s)
            practice = s.startswith("FP")
            ses.load(laps=True, telemetry=not practice, weather=True, messages=False)
            laps = laps_table(ses, key)
            if laps.empty:
                raise RuntimeError("no laps returned (not published yet, or no F1 TV login)")
            save("laps", laps, key)
            if not practice:
                save("results", results_table(ses, key), key)
            save("weather", weather_table(ses, key), key)
            if s in ("Q", "R"):
                save("telemetry", telemetry_table(ses, key), key)
            rows.append({**key, "status": "ok", "loaded_at": datetime.now(timezone.utc).isoformat(), "laps": len(laps), "source": "fastf1"})
            done += 1
            streak = 0
            log.info("loaded %s %s %s (%s): %d laps", year, rnd, s, name, len(laps))
        except Exception as e:
            rows.append({**key, "status": f"error: {type(e).__name__}: {e}"[:300], "loaded_at": datetime.now(timezone.utc).isoformat(), "laps": 0, "source": "fastf1"})
            streak += 1
            log.warning("failed %s %s %s: %s", year, rnd, s, e)
    if rows:
        m = manifest()
        m = m[~m.set_index(["year", "round", "session"]).index.isin([(r["year"], r["round"], r["session"]) for r in rows])]
        OUT.mkdir(parents=True, exist_ok=True)
        pd.concat([m, pd.DataFrame(rows)], ignore_index=True).to_parquet(MANIFEST, index=False)
    return {"pending": len(todo), "loaded": done, "failed": sum(1 for r in rows if r["status"] != "ok"),
            "remaining": max(0, len(todo) - done), "minutes": round((time.time() - t0) / 60, 1)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-sessions", type=int, default=40)
    ap.add_argument("--years", type=int, nargs="*")
    ap.add_argument("--budget-min", type=float, default=50, help="stop starting new sessions after this many minutes")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("fastf1").setLevel(logging.WARNING)
    print(run(a.max_sessions, a.years, a.budget_min))
