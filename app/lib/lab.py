"""Data for the 3D Lab: every driver's fastest lap of one session, resampled to a common grid of lap fractions."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from lib import data as D

N = 520                      # samples per lap (about every 10 m, the resolution of the telemetry table)
MIN_DRIVERS_XY = 3


def sessions() -> pd.DataFrame:
    """Race weekends that have telemetry, newest first."""
    return D.q("""
        select t.year, t.round, t.session, any_value(r.official_name) as official_name, any_value(c.name) as circuit,
               any_value(c.country) as country, count(distinct t.driver) as drivers
        from (select distinct year, round, session, driver from raw.ff1_telemetry) t
        join staging.stg_races r on r.year = t.year and r.round = t.round
        left join staging.stg_circuits c on c.circuit_id = r.circuit_id
        group by t.year, t.round, t.session order by t.year desc, t.round desc, t.session""")


def resample(g: pd.DataFrame, length: float | None = None, n: int = N) -> dict | None:
    """One driver's lap on n evenly spaced fractions of the lap. The feed's first and last samples fall up to a quarter
    of a second inside the lap, so the missing metres at both ends are added from the speed there."""
    g = g.sort_values("distance_m")
    d, t, lap = g.distance_m.to_numpy(float), g.time_s.to_numpy(float), float(g.lap_time_s.iloc[0])
    if len(g) < 100 or not np.isfinite(lap) or t[-1] > lap + 0.5 or t[-1] < lap * 0.97:
        return None
    head = float(t[0]) * float(g.speed.iloc[0]) / 3.6          # distance covered before the first sample
    d = d + head
    rest = max(lap - t[-1], 0.0)
    d_end = d[-1] + rest * float(g.speed.iloc[-1]) / 3.6
    if length and abs(d_end / length - 1) > 0.05:
        return None                      # the feed dropped samples: the integrated distance does not match the circuit
    f = np.linspace(0, 1, n)
    at = f * d_end
    num = lambda c: np.interp(at, d, g[c].to_numpy(float))  # noqa: E731
    near = np.clip(np.searchsorted(d, at), 0, len(d) - 1)
    td, tt = np.concatenate([[0.0], d]) if head > 0 else d, np.concatenate([[0.0], t]) if head > 0 else t
    time = np.interp(at, np.append(td, d_end), np.append(tt, lap)) if d_end > d[-1] else np.interp(at, td, tt)
    time = np.maximum.accumulate(time)
    time[0], time[-1] = 0.0, lap
    return {"t": time, "v": num("speed"), "th": np.clip(num("throttle"), 0, 100), "rpm": num("rpm"),
            "br": g.brake.to_numpy()[near].astype(int), "g": g.gear.to_numpy()[near].astype(int),
            "drs": g.drs.to_numpy()[near].astype(int), "x": num("x"), "y": num("y")}


def anchor_sectors(laps: dict, sectors: dict) -> list[float] | None:
    """Pin every lap to the official sector times. Lap start times in the feed are approximate, which shifts a whole
    trace by a few hundredths. The sector lines are at the same place for everyone, so: find each line as the median
    position at which the drivers reach their official time, then stretch each driver's clock to hit it exactly. Returns where the two lines are, as fractions of the lap."""
    f = np.linspace(0, 1, N)
    known = {c: v for c, v in sectors.items() if c in laps and np.isfinite(v).all() and abs(sum(v) - laps[c][0]) < 0.02}
    if len(known) < 5:
        return None
    lines = [float(np.median([np.interp(np.cumsum(v)[k], laps[c][1]["t"], f) for c, v in known.items()])) for k in (0, 1)]
    for c, v in known.items():
        t = laps[c][1]["t"]
        miss = [float(np.cumsum(v)[k] - np.interp(lines[k], f, t)) for k in (0, 1)]
        if max(abs(m) for m in miss) > 0.8:
            continue                                            # a real outlier: leave it alone
        t2 = np.maximum.accumulate(t + np.interp(f, [0, *lines, 1], [0, *miss, 0]))
        laps[c][1]["t"] = t2
    return [round(v, 4) for v in lines]


def smooth_closed(a: np.ndarray, k: int = 2) -> np.ndarray:
    """Light circular moving average (the feed samples position about four times a second)."""
    a = a[:-1]
    out = sum(np.roll(a, i) for i in range(-k, k + 1)) / (2 * k + 1)
    return np.append(out, out[0])


@st.cache_data(ttl=D.KEEP_S, show_spinner=False)
def payload(year: int, rnd: int, session: str) -> dict | None:
    tel = D.q("select * from raw.ff1_telemetry where year = ? and round = ? and session = ?", (year, rnd, session))
    if tel.empty:
        return None
    res = D.q("""select driver, any_value(driver_number) num, any_value(full_name) full_name, any_value(team) team, any_value(team_color) color
                 from raw.ff1_results where year = ? and round = ? group by driver""", (year, rnd)).set_index("driver")
    tyres = D.q("""select driver, lap_number, lap_time_s, s1_s, s2_s, s3_s, compound, tyre_life from raw.ff1_laps
                   where year = ? and round = ? and session = ? and lap_time_s is not null""", (year, rnd, session))
    race = D.q("""select r.official_name, r.course_length_km, r.turns, c.name circuit, c.country from staging.stg_races r
                  left join staging.stg_circuits c using (circuit_id) where r.year = ? and r.round = ?""", (year, rnd)).iloc[0]
    length = float(race.course_length_km) * 1000 if race.course_length_km == race.course_length_km else None
    laps = {}
    for code, g in tel.groupby("driver"):
        r = resample(g, length)
        if r is not None:
            laps[code] = (float(g.lap_time_s.iloc[0]), r)
    if len(laps) < 2:
        return None
    sectors = {}
    for code, (lap, _) in laps.items():
        m = tyres[(tyres.driver == code) & ((tyres.lap_time_s - lap).abs() < 0.002)]
        if len(m):
            sectors[code] = m.iloc[0][["s1_s", "s2_s", "s3_s"]].to_numpy(float)
    lines = anchor_sectors(laps, sectors)
    xy = [(r["x"], r["y"]) for _, r in laps.values() if np.isfinite(r["x"]).all() and np.isfinite(r["y"]).all()]
    x = y = None
    if len(xy) >= MIN_DRIVERS_XY:
        # the circuit is the median path of all drivers, so one car's position glitches do not bend the track
        x = smooth_closed(np.median([p[0] for p in xy], axis=0) / 10)      # the feed uses 1/10 m
        y = smooth_closed(np.median([p[1] for p in xy], axis=0) / 10)
        path = np.hypot(np.diff(x), np.diff(y)).sum()
        if length and abs(path / length - 1) > 0.06:
            x = None                                                       # gaps in the position feed
    if x is not None:
        x, y = x - (x.max() + x.min()) / 2, y - (y.max() + y.min()) / 2
        track_x, track_y = [round(float(v), 1) for v in x], [round(float(v), 1) for v in y]
    else:                                 # take the track from the same weekend's qualifying
        other = payload(year, rnd, "Q") if session == "R" else None
        if other is None:
            return None
        track_x, track_y = other["x"], other["y"]
    ints = lambda a: [int(round(v)) for v in a]  # noqa: E731
    drivers = []
    for code, (lap, r) in sorted(laps.items(), key=lambda kv: kv[1][0]):
        info = res.loc[code] if code in res.index else None
        ty = tyres[(tyres.driver == code) & ((tyres.lap_time_s - lap).abs() < 0.002)]
        ty = ty.iloc[0] if len(ty) else None
        ok = lambda v: v is not None and v == v  # noqa: E731
        drivers.append({
            "code": code, "num": str(info.num) if info is not None and ok(info.num) else "",
            "name": str(info.full_name).title() if info is not None and ok(info.full_name) else code,
            "team": str(info.team) if info is not None and ok(info.team) else "",
            "color": str(info.color) if info is not None and ok(info.color) else "#A2A2AB",
            "lap": round(lap, 3), "lapNo": int(ty.lap_number) if ty is not None else None,
            "tyre": str(ty.compound) if ty is not None and ok(ty.compound) else None,
            "age": int(ty.tyre_life) if ty is not None and ok(ty.tyre_life) else None,
            "t": [round(float(v), 3) for v in r["t"]], "v": ints(r["v"]), "th": ints(r["th"]), "rpm": ints(r["rpm"]),
            "br": ints(r["br"]), "g": ints(r["g"]), "drs": round(float(np.mean(r["drs"])), 3)})
    return {"id": f"{year}-{rnd}-{session}", "year": year, "round": rnd, "session": session, "event": str(race.official_name),
            "circuit": str(race.circuit), "country": str(race.country), "length": length,
            "turns": int(race.turns) if race.turns == race.turns else None,
            "x": track_x, "y": track_y, "lines": lines or [1 / 3, 2 / 3], "drivers": drivers}


@st.cache_data(ttl=D.KEEP_S, show_spinner=False)
def outline(circuit_id: str) -> dict | None:
    """A light outline of a circuit from the newest qualifying lap whose position trace is complete."""
    t = D.q("""
        with s as (select t.year, t.round, any_value(r.course_length_km) * 1000 as length from (select distinct year, round from raw.ff1_telemetry) t
                   join staging.stg_races r on r.year = t.year and r.round = t.round where r.circuit_id = ? group by t.year, t.round
                   order by t.year desc, t.round desc limit 2)
        select t.year, t.driver, t.lap_time_s, t.distance_m, t.x / 10 as x, t.y / 10 as y, s.length
        from raw.ff1_telemetry t join s on s.year = t.year and s.round = t.round
        where t.session = 'Q' and t.x is not null order by t.year desc, t.lap_time_s, t.driver, t.distance_m""", (circuit_id,))
    for (_, lap, _), g in t.groupby(["year", "lap_time_s", "driver"], sort=False):
        x, y = g.x.to_numpy(float), g.y.to_numpy(float)
        if len(x) < 100 or abs(np.hypot(np.diff(x), np.diff(y)).sum() / g.length.iloc[0] - 1) > 0.05:
            continue
        x, y = smooth_closed(np.append(x, x[0]))[::3], smooth_closed(np.append(y, y[0]))[::3]
        return {"x": x.round(1).tolist(), "y": y.round(1).tolist()}
    return None


def outline_path(o: dict, w: float = 100, h: float = 70, pad: float = 6) -> str:
    """The outline as an SVG path fitted into w x h, turned so its long side lies flat."""
    x, y = np.array(o["x"]), -np.array(o["y"])
    best = None
    for a in np.arange(0, np.pi, np.pi / 18):
        u, v = x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a)
        k = min((w - 2 * pad) / np.ptp(u), (h - 2 * pad) / np.ptp(v))
        if best is None or k > best[0]:
            best = (k, u, v)
    k, u, v = best
    u, v = (u - (u.max() + u.min()) / 2) * k + w / 2, (v - (v.max() + v.min()) / 2) * k + h / 2
    return "M" + "L".join(f"{a:.1f} {b:.1f}" for a, b in zip(u, v)) + "Z"


@st.cache_data(ttl=D.KEEP_S, show_spinner=False)
def outline_svg(circuit_id: str, w: float = 100, h: float = 70, pad: float = 6) -> str | None:
    """outline_path for a circuit, kept: finding the best angle for 24 circuits took most of the landing page's time."""
    o = outline(circuit_id)
    return outline_path(o, w, h, pad) if o else None
