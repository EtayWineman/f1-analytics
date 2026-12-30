"""Incremental OpenF1 ingestion (2023 onwards): the fallback when there is no F1 TV login for FastF1.

Since October 2026 Formula 1's live-timing archive (what FastF1 reads) needs an F1 TV Access account. OpenF1
(https://openf1.org) serves the same timing feed for 2023 onwards, free for historical data, at up to 30 requests
a minute. This module writes exactly the tables and file layout that ingest_fastf1.py writes, so everything
downstream is unchanged:

    data/lake/fastf1/<laps|results|weather|telemetry>/<year>_<round>_<session>.parquet  + _manifest.parquet

Differences from FastF1, all handled here: track status per lap is rebuilt from race-control messages
(safety car / VSC), race positions per lap from lap end times, and the distance along a telemetry lap by
integrating speed over time.
"""
from __future__ import annotations

import argparse
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from config import LAKE, TELEMETRY_STEP_M
from ingest_fastf1 import MANIFEST, OUT, manifest, save

API = "https://api.openf1.org/v1"
FIRST_SEASON = 2023
MIN_INTERVAL_S = 2.15            # stay under the free tier's 30 requests per minute
SESSIONS = {"Qualifying": "Q", "Sprint": "S", "Race": "R", "Practice 1": "FP1", "Practice 2": "FP2", "Practice 3": "FP3"}
PRIO = {"Q": 0, "S": 1, "R": 2, "FP1": 3, "FP2": 4, "FP3": 5}
log = logging.getLogger("openf1-ingest")
_last = [0.0]


def get(endpoint: str, **params) -> list[dict]:
    """GET one OpenF1 endpoint. Params whose key ends in an operator (e.g. 'date>=') are passed through as is."""
    parts = []
    for k, v in params.items():
        op = next((o for o in (">=", "<=", ">", "<") if k.endswith(o)), None)
        key = k[: -len(op)] if op else k
        parts.append(f"{key}{op or '='}{urllib.parse.quote(str(v), safe=':-.+T')}")
    url = f"{API}/{endpoint}?" + "&".join(parts)
    for attempt in range(5):
        wait = MIN_INTERVAL_S - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "f1-analytics (github.com/EtayWineman/f1-analytics)"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read() or b"[]")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []                          # OpenF1 answers 404 for "no rows"
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(float(e.headers.get("Retry-After") or 10 * (attempt + 1)))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"OpenF1 kept failing: {url}")


def ts(s) -> pd.Series:
    return pd.to_datetime(s, utc=True, format="ISO8601")


# ------------------------------------------------------------------ which sessions are new
def calendar() -> pd.DataFrame:
    races = pd.read_parquet(LAKE / "f1db" / "races.parquet", columns=["year", "round", "date"])
    races["date"] = pd.to_datetime(races["date"]).dt.date
    return races


def pending(now: datetime, years: list[int], loaded_too: bool = False) -> list[dict]:
    done = set() if loaded_too else {(int(r.year), int(r.round), r.session) for r in manifest().itertuples() if r.status == "ok"}
    cal = calendar()
    todo = []
    for year in years:
        ses = pd.DataFrame(get("sessions", year=year))
        if ses.empty:
            continue
        ses = ses[ses.session_name.isin(SESSIONS) & ~ses.get("is_cancelled", pd.Series(False, index=ses.index)).fillna(False).astype(bool)]
        ses["start"], ses["end"] = ts(ses.date_start), ts(ses.date_end)
        # the round comes from F1DB: match each meeting's race (or last session) date to the calendar, ±1 day
        cy = cal[cal.year == year]
        for meeting, g in ses.groupby("meeting_key"):
            race_day = g[g.session_name == "Race"].start.dt.date
            day = race_day.iloc[0] if len(race_day) else g.start.max().date()
            m = cy[(pd.to_datetime(cy.date) - pd.Timestamp(day)).abs() <= pd.Timedelta(days=1)]
            if m.empty:
                log.warning("no F1DB round for OpenF1 meeting %s on %s", meeting, day)
                continue
            rnd = int(m["round"].iloc[0])
            for r in g.itertuples():
                s = SESSIONS[r.session_name]
                if r.end > now - timedelta(hours=3) or (year, rnd, s) in done:
                    continue
                todo.append({"year": year, "round": rnd, "session": s, "session_key": int(r.session_key),
                             "start": r.start, "name": f"{r.location} {r.session_name}"})
    return todo


# ------------------------------------------------------------------ tables
def track_status_intervals(rc: pd.DataFrame, session_end: pd.Timestamp) -> list[tuple[pd.Timestamp, pd.Timestamp, str]]:
    """Safety-car ('4') and virtual-safety-car ('6') periods, rebuilt from race-control messages."""
    if rc.empty or "message" not in rc:
        return []
    rc = rc.assign(t=ts(rc.date)).sort_values("t")
    out, open_ = [], {}
    for r in rc.itertuples():
        msg = str(r.message).upper()
        if "VIRTUAL SAFETY CAR DEPLOYED" in msg:
            open_.setdefault("6", r.t)
        elif "VIRTUAL SAFETY CAR ENDING" in msg and "6" in open_:
            out.append((open_.pop("6"), r.t, "6"))
        elif "SAFETY CAR DEPLOYED" in msg:
            open_.setdefault("4", r.t)
        elif ("SAFETY CAR IN THIS LAP" in msg or "SAFETY CAR ENDING" in msg) and "4" in open_:
            out.append((open_.pop("4"), r.t + pd.Timedelta(seconds=90), "4"))   # the SC lap itself is neutralised
    out += [(t0, session_end, k) for k, t0 in open_.items()]
    return out


def laps_table(sk: int, key: dict, drivers: pd.DataFrame, session_end: pd.Timestamp) -> tuple[pd.DataFrame, dict]:
    L = pd.DataFrame(get("laps", session_key=sk))
    if L.empty:
        return L, {}
    st = pd.DataFrame(get("stints", session_key=sk))
    pit = pd.DataFrame(get("pit", session_key=sk))
    rc = pd.DataFrame(get("race_control", session_key=sk))
    L["t0"] = ts(L.date_start)
    L["t1"] = L.t0 + pd.to_timedelta(L.lap_duration, unit="s")
    # tyres: each lap gets its stint's compound and its age on that lap
    L["compound"], L["stint"], L["tyre_life"], L["fresh_tyre"] = None, np.nan, np.nan, None
    for s in st.itertuples() if not st.empty else []:
        m = (L.driver_number == s.driver_number) & L.lap_number.between(s.lap_start, s.lap_end or 999)
        age0 = s.tyre_age_at_start if pd.notna(s.tyre_age_at_start) else 0
        L.loc[m, "compound"] = s.compound
        L.loc[m, "stint"] = s.stint_number
        L.loc[m, "tyre_life"] = age0 + 1 + (L.loc[m, "lap_number"] - s.lap_start)
        L.loc[m, "fresh_tyre"] = age0 == 0
    pit_laps = set(zip(pit.driver_number, pit.lap_number)) if not pit.empty else set()
    deleted = set()
    if not rc.empty and "message" in rc:
        for r in rc[rc.message.str.contains("DELETED", case=False, na=False)].itertuples():
            if pd.notna(r.driver_number) and pd.notna(r.lap_number):
                deleted.add((int(r.driver_number), int(r.lap_number)))
    status = pd.Series("1", index=L.index)
    for a, b, k in track_status_intervals(rc, session_end):
        status[(L.t0 < b) & (L.t1.fillna(L.t0) > a)] = k
    # race positions per lap: order of crossing the line at the end of each lap
    pos = pd.Series(np.nan, index=L.index)
    if key["session"] in ("R", "S"):
        ends = L.t1.fillna(L.groupby("driver_number").t0.shift(-1))
        pos = L.assign(e=ends).groupby("lap_number").e.rank(method="first")
    t_ref = L.t0.min()
    d = drivers.set_index("driver_number")
    out = pd.DataFrame({
        "driver": L.driver_number.map(d.name_acronym), "driver_number": L.driver_number.astype(str),
        "team": L.driver_number.map(d.team_name), "lap_number": L.lap_number.astype(float), "lap_time_s": L.lap_duration,
        "s1_s": L.duration_sector_1, "s2_s": L.duration_sector_2, "s3_s": L.duration_sector_3,
        "speed_i1": L.i1_speed, "speed_i2": L.i2_speed, "speed_fl": np.nan, "speed_st": L.st_speed,
        "compound": L.compound, "tyre_life": L.tyre_life.astype(float), "fresh_tyre": L.fresh_tyre.astype("boolean"),
        "stint": L.stint.astype(float), "pit_in": [(a, b) in pit_laps for a, b in zip(L.driver_number, L.lap_number)],
        "pit_out": L.is_pit_out_lap.fillna(False).astype(bool), "track_status": status, "position": pos.astype(float),
        "is_accurate": L.lap_duration.notna() & ~L.is_pit_out_lap.fillna(False).astype(bool),
        "deleted": [(a, b) in deleted for a, b in zip(L.driver_number, L.lap_number)],
        "lap_start_s": (L.t0 - t_ref).dt.total_seconds(),
    })
    for k, v in reversed(list(key.items())):
        out.insert(0, k, v)
    starts = {(int(n), int(l)): t for n, l, t in zip(L.driver_number, L.lap_number, L.t0)}   # absolute lap starts
    return out, starts


def results_table(sk: int, key: dict, drivers: pd.DataFrame) -> pd.DataFrame:
    R = pd.DataFrame(get("session_result", session_key=sk))
    if R.empty:
        return R
    grid = pd.DataFrame(get("starting_grid", session_key=sk)) if key["session"] == "R" else pd.DataFrame()
    g = grid.set_index("driver_number").position if not grid.empty else pd.Series(dtype=float)
    d = drivers.set_index("driver_number")
    dur = R.duration
    q = [dur.map(lambda x, i=i: x[i] if isinstance(x, list) and len(x) > i else None) for i in range(3)]
    status = np.select([R.dsq.fillna(False), R.dns.fillna(False), R.dnf.fillna(False)], ["Disqualified", "Did not start", "Retired"], "Finished")
    out = pd.DataFrame({
        "driver": R.driver_number.map(d.name_acronym), "driver_number": R.driver_number.astype(str),
        "full_name": R.driver_number.map(d.full_name), "team": R.driver_number.map(d.team_name),
        "team_color": "#" + R.driver_number.map(d.team_colour).fillna("888888").astype(str),
        "position": R.position.astype(float), "grid": R.driver_number.map(g).astype(float), "status": status, "points": np.nan,
        "q1_s": q[0], "q2_s": q[1], "q3_s": q[2], "time_s": dur.map(lambda x: x if isinstance(x, (int, float)) else None),
    })
    for k, v in reversed(list(key.items())):
        out.insert(0, k, v)
    return out


def weather_table(sk: int, key: dict) -> pd.DataFrame:
    W = pd.DataFrame(get("weather", session_key=sk))
    if W.empty:
        return W
    return pd.DataFrame([{**key, "air_temp_c": W.air_temperature.mean(), "track_temp_c": W.track_temperature.mean(),
                          "track_temp_max_c": W.track_temperature.max(), "humidity": W.humidity.mean(),
                          "rainfall": bool(pd.to_numeric(W.rainfall, errors="coerce").fillna(0).gt(0).any()),
                          "wind_speed": W.wind_speed.mean()}])


def telemetry_table(sk: int, key: dict, laps: pd.DataFrame, starts: dict) -> pd.DataFrame:
    """Each driver's fastest lap from car_data + location, on the same 10 m grid FastF1 telemetry uses."""
    frames = []
    ok = laps[laps.lap_time_s.notna() & ~laps.pit_out & ~laps.deleted]
    for drv, g in ok.groupby("driver"):
        lap = g.loc[g.lap_time_s.idxmin()]
        num = int(lap.driver_number)
        raw = starts.get((num, int(lap.lap_number)))
        if raw is None or pd.isna(raw):
            continue
        t0, t1 = raw - pd.Timedelta(seconds=0.5), raw + pd.Timedelta(seconds=lap.lap_time_s + 0.5)
        iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S.%f")  # noqa: E731
        car = pd.DataFrame(get("car_data", session_key=sk, driver_number=num, **{"date>=": iso(t0), "date<=": iso(t1)}))
        if len(car) < 50:
            continue
        loc = pd.DataFrame(get("location", session_key=sk, driver_number=num, **{"date>=": iso(t0), "date<=": iso(t1)}))
        car["t"] = (ts(car.date) - raw).dt.total_seconds()
        car = car.sort_values("t").drop_duplicates("t")
        car = car[(car.t >= 0) & (car.t <= lap.lap_time_s)]
        if len(car) < 50:
            continue
        t = car.t.to_numpy()
        v = car.speed.to_numpy(float) / 3.6
        dist = np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(t))])
        grid = np.arange(0, dist.max(), TELEMETRY_STEP_M)
        f = pd.DataFrame({"distance_m": grid})
        for col, src in [("speed", "speed"), ("throttle", "throttle"), ("rpm", "rpm")]:
            f[col] = np.interp(grid, dist, car[src].to_numpy(float))
        if len(loc) > 10:
            lt = (ts(loc.date) - raw).dt.total_seconds().to_numpy()
            o = np.argsort(lt)
            d_at = np.interp(lt[o], t, dist)
            f["x"] = np.interp(grid, d_at, loc.x.to_numpy(float)[o])
            f["y"] = np.interp(grid, d_at, loc.y.to_numpy(float)[o])
        else:
            f["x"], f["y"] = np.nan, np.nan
        f["gear"] = np.round(np.interp(grid, dist, car.n_gear.to_numpy(float))).astype("int8")
        f["brake"] = np.interp(grid, dist, car.brake.to_numpy(float)) > 50
        f["drs"] = np.interp(grid, dist, car.drs.to_numpy(float)) >= 10
        f["time_s"] = np.interp(grid, dist, t)
        f.insert(0, "lap_time_s", float(lap.lap_time_s))
        f.insert(0, "driver", drv)
        for k, val in reversed(list(key.items())):
            f.insert(0, k, val)
        frames.append(f)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


# ------------------------------------------------------------------ run
def load_session(p: dict) -> int:
    key = {"year": p["year"], "round": p["round"], "session": p["session"]}
    sk = p["session_key"]
    drivers = pd.DataFrame(get("drivers", session_key=sk)).drop_duplicates("driver_number", keep="last")
    if drivers.empty:
        raise RuntimeError("no drivers published for this session")
    end = p["start"] + pd.Timedelta(hours=3)
    laps, starts = laps_table(sk, key, drivers, end)
    if laps.empty:
        raise RuntimeError("no laps published for this session")
    save("laps", laps, key)
    save("weather", weather_table(sk, key), key)
    if not p["session"].startswith("FP"):
        save("results", results_table(sk, key, drivers), key)
    if p["session"] in ("Q", "R"):
        save("telemetry", telemetry_table(sk, key, laps, starts), key)
    return len(laps)


def run(max_sessions: int, years: list[int] | None, budget_min: float) -> dict:
    now = datetime.now(timezone.utc)
    years = [y for y in (years or range(FIRST_SEASON, now.year + 1)) if y >= FIRST_SEASON]
    todo = sorted(pending(now, years), key=lambda x: (-x["year"], -x["round"], PRIO[x["session"]]))
    t0, rows, done = time.time(), [], 0
    for p in todo[:max_sessions]:
        if (time.time() - t0) / 60 > budget_min:
            log.info("time budget reached")
            break
        key = {"year": p["year"], "round": p["round"], "session": p["session"]}
        try:
            n = load_session(p)
            rows.append({**key, "status": "ok", "loaded_at": datetime.now(timezone.utc).isoformat(), "laps": n, "source": "openf1"})
            done += 1
            log.info("loaded %s %s %s (%s): %d laps", p["year"], p["round"], p["session"], p["name"], n)
        except Exception as e:
            rows.append({**key, "status": f"error: {type(e).__name__}: {e}"[:300], "loaded_at": datetime.now(timezone.utc).isoformat(),
                         "laps": 0, "source": "openf1"})
            log.warning("failed %s %s %s: %s", p["year"], p["round"], p["session"], e)
    if rows:
        m = manifest()
        m = m[~m.set_index(["year", "round", "session"]).index.isin([(r["year"], r["round"], r["session"]) for r in rows])]
        OUT.mkdir(parents=True, exist_ok=True)
        pd.concat([m, pd.DataFrame(rows)], ignore_index=True).to_parquet(MANIFEST, index=False)
    return {"source": "openf1", "pending": len(todo), "loaded": done, "failed": sum(1 for r in rows if r["status"] != "ok"),
            "remaining": max(0, len(todo) - done), "minutes": round((time.time() - t0) / 60, 1)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-sessions", type=int, default=40)
    ap.add_argument("--years", type=int, nargs="*")
    ap.add_argument("--budget-min", type=float, default=50)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    print(run(a.max_sessions, a.years, a.budget_min))
