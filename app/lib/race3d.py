"""Data for the 3D race replay: when every car crossed every timing line, and what happened in between.

Each lap has three timed lines (the two sector lines and the finish). Their times are exact, so the replay is exact there;
between two lines the page moves a car the way the reference lap does. Two hours of racing fit in about 60 KB this way.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
import streamlit as st

from lib import data as D

STOPPED_S = 120        # no car crosses any line for this long: the race is stopped (red flag)
STOPPED_AS = 6         # how long the replay stays on a stoppage
LANE_IN = 0.4          # share of the time in the pit lane that falls before the finish line


def line_times(g: pd.DataFrame, zero: float) -> tuple[list[float], int]:
    """One driver's crossing times: [start, line 1, line 2, finish, line 1, ...], and the number of completed laps.
    A lap ends when the next one starts, which survives red flags; lap and sector times fill in the rest."""
    g = g.drop_duplicates("lap_number").set_index("lap_number")
    n = int(g.index.max())
    g = g.reindex(range(1, n + 1))
    start = g.lap_start_s.to_numpy(float) - zero
    lap, s1, s2, s3 = (g[c].to_numpy(float) for c in ("lap_time_s", "s1_s", "s2_s", "s3_s"))
    t = np.full(3 * n + 1, np.nan)
    t[0] = 0.0
    if n > 1:
        t[3:-1:3] = start[1:]
    for i in range(n):
        a = t[3 * i]
        if np.isnan(t[3 * i + 3]):
            t[3 * i + 3] = a + (lap[i] if lap[i] == lap[i] else s1[i] + s2[i] + s3[i])
        t[3 * i + 1], t[3 * i + 2] = a + s1[i], a + s1[i] + s2[i]
        if np.isnan(t[3 * i + 2]):
            t[3 * i + 2] = t[3 * i + 3] - s3[i]
    # sector lines that do not fit between the start and the end of their lap are feed errors
    ends = t[::3]
    good = np.maximum.accumulate(np.where(np.isnan(ends), -np.inf, ends))
    ends[~np.isnan(ends) & (ends < good)] = np.nan
    for i in range(n):
        a, b = t[3 * i], t[3 * i + 3]
        x, y = t[3 * i + 1], t[3 * i + 2]
        if not (x > a) or x >= b or x >= y:
            t[3 * i + 1] = np.nan
        if not (y > a) or y >= b:
            t[3 * i + 2] = np.nan
    known = np.flatnonzero(~np.isnan(t))
    last = int(known[-1])
    share = [np.nanmedian(v) if np.isfinite(v).any() else 30.0 for v in (s1, s2, s3)]
    x = np.concatenate([[0], np.cumsum(np.tile(share, n))])[: last + 1]
    t = np.interp(x, x[known], t[known])                           # a missing line sits where this driver usually crosses it
    return t.tolist(), last // 3


def trim_parked(t: list[float], cuts: list[tuple[float, float]]) -> list[float]:
    """A car that stops for good can still get a last crossing many minutes later, when it is pushed back to the garage."""
    seg = np.diff(t)
    if len(seg) < 9:
        return t
    limit = 4 * float(np.median(seg))
    while len(seg) and seg[-1] > limit and not any(t[-2] <= a <= t[-1] for a, _ in cuts):
        t, seg = t[:-1], seg[:-1]
    return t


def stoppages(times: list[list[float]]) -> list[tuple[float, float]]:
    """(from, seconds) for every spell in which no car crossed any line."""
    t = np.unique(np.concatenate([np.asarray(x) for x in times]))
    gap = np.diff(t)
    return [(float(t[i]), float(gap[i])) for i in np.flatnonzero(gap > STOPPED_S)]


def squeeze(cuts: list[tuple[float, float]]):
    """A clock without the stoppages: each one passes in a few seconds."""
    if not cuts:
        return lambda t: t
    x, y, off = [0.0], [0.0], 0.0
    for a, d in cuts:
        x += [a, a + d]
        y += [a - off, a - off + STOPPED_AS]
        off += d - STOPPED_AS
    end = x[-1] + 1e5
    return lambda t: float(np.interp(t, x + [end], y + [end - off]))


def neutral(msg: pd.DataFrame, lead: np.ndarray, end: float, cuts: list[tuple[float, float]] = ()) -> list[dict]:
    """Safety car, virtual safety car and red flag periods from race-control messages. A red flag lasts until cars cross the
    timing lines again: the restart itself is only announced ahead of time ("RACE WILL RESUME AT 15:33")."""
    out, open_ = [], {}
    restart = lambda t: float(lead[lead > t][0]) if (lead > t).any() else end  # noqa: E731
    for r in msg.sort_values("t_s").itertuples():
        m = str(r.message).upper()
        if "VIRTUAL SAFETY CAR DEPLOYED" in m or m.startswith("VSC DEPLOYED"):
            open_.setdefault("vsc", r.t_s)
        elif "VIRTUAL SAFETY CAR ENDING" in m or m.startswith("VSC ENDING"):
            if "vsc" in open_:
                out.append({"k": "vsc", "a": open_.pop("vsc"), "b": r.t_s})
        elif "SAFETY CAR DEPLOYED" in m:
            if "vsc" in open_:                                   # upgraded to a full safety car
                out.append({"k": "vsc", "a": open_.pop("vsc"), "b": r.t_s})
            open_.setdefault("sc", r.t_s)
        elif "SAFETY CAR IN THIS LAP" in m and "sc" in open_:
            out.append({"k": "sc", "a": open_.pop("sc"), "b": restart(r.t_s)})       # racing resumes at the line
        elif str(r.flag) == "RED" or m == "RED FLAG" or m.startswith("RED FLAG -"):          # the wording changed in 2026
            for k in ("sc", "vsc"):
                if k in open_:
                    out.append({"k": k, "a": open_.pop(k), "b": r.t_s})
            back = r.t_s
            for a, d in cuts:
                if a + d > r.t_s and a < back + 400:
                    back = a + d
            if back > r.t_s:
                out.append({"k": "red", "a": r.t_s, "b": back})
            elif r.t_s > end - 600:                              # never restarted
                out.append({"k": "red", "a": r.t_s, "b": end})
            # otherwise the stoppage came on lap 1 and the timing data starts at the restart: nothing to show
    return out + [{"k": k, "a": a, "b": end} for k, a in open_.items()]


def neutral_from_laps(laps: pd.DataFrame, T: dict) -> list[dict]:
    """The same from lap data alone, for races without messages: a lap is marked if the period touched it, so the period
    began while every car was on its first marked lap and ended while every car was on its last."""
    runs = []
    for code, g in laps.groupby("driver"):
        if code not in T:
            continue
        s = g.drop_duplicates("lap_number").set_index("lap_number").track_status
        for k, name in (("4", "sc"), ("6", "vsc")):
            on = [int(i) for i in s.index[s == k] if 3 * int(i) < len(T[code])]
            for i in on:
                if i - 1 not in on:
                    j = i
                    while j + 1 in on:
                        j += 1
                    runs.append((name, T[code][3 * i - 3], T[code][3 * i], T[code][3 * j - 3], T[code][3 * j]))
    out = []
    for r in sorted(runs, key=lambda r: r[1]):
        for o in out:
            if o["k"] == r[0] and r[1] < o["hi"] and r[4] > o["lo"]:
                o["r"].append(r)
                o["lo"], o["hi"] = min(o["lo"], r[1]), max(o["hi"], r[4])
                break
        else:
            out.append({"k": r[0], "lo": r[1], "hi": r[4], "r": [r]})
    return [{"k": o["k"], "a": float(np.median([(x[1] + x[2]) / 2 for x in o["r"]])), "b": float(np.median([x[4] for x in o["r"]]))}
            for o in out if len(o["r"]) >= 3]


def join(zones: list[dict]) -> list[dict]:
    """One period per red flag: a few cars rolling into the pits split it in the timing data."""
    out = []
    for z in sorted(zones, key=lambda z: z["a"]):
        if out and z["k"] == "red" == out[-1]["k"] and z["a"] - out[-1]["b"] < 400:
            out[-1]["b"] = max(out[-1]["b"], z["b"])
        else:
            out.append(dict(z))
    return out


PENALTY = re.compile(r"(?:FIA STEWARDS: )?(.*?(?:PENALTY|DISQUALIFIED|STOP.AND.GO|DRIVE.THROUGH).*?) FOR CAR (\d+) \((\w+)\)(?: - (.*))?$")


def penalties(msg: pd.DataFrame) -> list[dict]:
    out = []
    for r in msg.itertuples():
        m = str(r.message).upper()
        if "SERVED" in m or "NO FURTHER" in m or not (p := PENALTY.match(m)):
            continue
        why = re.sub(r"\s*\(.*?\)|\s*-\s*INCIDENT.*", "", p[4] or "").lower().strip()
        out.append({"t": float(r.t_s), "k": "penalty", "who": p[3], "text": f"{p[3]}: {p[1].lower().strip()}" + (f", {why}" if why else "")})
    return out


def passes(T: dict, busy: dict, usual: dict, blocked: list[dict]) -> list[dict]:
    """On-track passes: two cars on the same lap swap places between one finish line and the next, with neither in the pits
    and the loser not simply slow (a spin, damage). The moment is where their gaps cross between two timing lines."""
    out, codes = [], list(T)
    n = max(len(t) for t in T.values()) // 3
    for lap in range(2, n + 1):
        i0, i1 = 3 * lap - 3, 3 * lap
        on = [c for c in codes if len(T[c]) > i1 and lap not in busy[c]]
        on.sort(key=lambda c: T[c][i1])
        for i, a in enumerate(on):
            for b in on[i + 1:]:
                if T[a][i0] <= T[b][i0] or T[b][i1] - T[b][i0] > usual[b] * 1.06:
                    continue
                gap = [T[a][k] - T[b][k] for k in range(i0, i1 + 1)]           # positive: a is behind
                k = next(k for k in range(3) if gap[k] > 0 >= gap[k + 1] or k == 2)
                u = gap[k] / (gap[k] - gap[k + 1]) if gap[k] > gap[k + 1] else 0.5
                t = T[a][i0 + k] + np.clip(u, 0, 1) * (T[a][i0 + k + 1] - T[a][i0 + k])
                if any(z["a"] <= t <= z["b"] for z in blocked):
                    continue
                pos = 1 + sum(1 for c in codes if len(T[c]) > i1 and c != a and T[c][i1] < T[a][i1])
                out.append({"t": float(t), "k": "pass", "who": a, "on": b, "pos": pos, "text": f"{a} passes {b} for P{pos}"})
    return out


@st.cache_data(ttl=D.KEEP_S, show_spinner=False)
def race(year: int, rnd: int) -> dict | None:
    laps = D.q("""select driver, driver_number, lap_number, lap_start_s, lap_time_s, s1_s, s2_s, s3_s, compound, tyre_life, pit_in, pit_out, track_status
                  from raw.ff1_laps where year = ? and round = ? and session = 'R' and driver is not null order by driver, lap_number""", (year, rnd))
    if laps.empty or laps.driver.nunique() < 5:
        return None
    info = D.q("""select driver, any_value(driver_number) num, any_value(full_name) as full_name, any_value(team) team, any_value(team_color) color
                  from raw.ff1_results where year = ? and round = ? group by driver""", (year, rnd)).set_index("driver")
    res = D.q("""select driver_code, position, grid, laps, race_time_s, reason_retired from marts.fct_results
                 where year = ? and round = ? and session = 'R' and driver_code is not null""", (year, rnd)).drop_duplicates("driver_code").set_index("driver_code")
    msg = D.q("select * from raw.ff1_messages where year = ? and round = ? and t_s is not null", (year, rnd)) if _has("ff1_messages") else pd.DataFrame()
    stop = D.q("select driver_number, lap_number, stop_s, lane_s, t_s from raw.ff1_pits where year = ? and round = ?", (year, rnd)) if _has("ff1_pits") else pd.DataFrame()
    lane = D.q("""select d.abbreviation as code, p.lap, p.pit_lane_s from staging.stg_pit_stops p join staging.stg_drivers d using (driver_id)
                  where p.year = ? and p.round = ?""", (year, rnd))
    zero = float(np.nanmedian(laps[laps.lap_number == 1].lap_start_s))
    T, done = {}, {}
    for code, g in laps.groupby("driver"):
        t, n = line_times(g, zero)
        if len(t) > 1:
            T[code], done[code] = t, n
    if len(T) < 5:
        return None
    if not msg.empty:
        msg = msg.assign(t_s=msg.t_s - zero)
    official = res.laps.max()
    if official == official and max(done.values()) < 0.6 * official:
        return None                                                # the feed lost most of this race
    end = max(t[-1] for t in T.values())
    lead = np.array([min(t[i] for t in T.values() if len(t) > i) for i in range(0, max(len(t) for t in T.values()), 3)])
    cuts = stoppages(list(T.values()))
    T = {c: trim_parked(t, cuts) for c, t in T.items()}
    done = {c: len(t) // 3 for c, t in T.items()}
    zones = neutral(msg, lead, end, cuts) if not msg.empty else neutral_from_laps(laps, T)
    if msg.empty:
        zones += [{"k": "red", "a": a, "b": a + d} for a, d in cuts]
    zones = join([z for z in zones if z["b"] > max(z["a"], 0) and z["a"] < end])
    total = int(max(done.values()))
    win = float(res.race_time_s.min())
    events, drivers, busy, usual = penalties(msg) if not msg.empty else [], [], {}, {}
    for code, g in laps.groupby("driver"):
        if code not in T:
            continue
        t, by = T[code], g.drop_duplicates("lap_number").set_index("lap_number")
        i = info.loc[code] if code in info.index else None
        r = res.loc[code] if code in res.index else None
        num = lambda v: int(v) if v is not None and v == v else None  # noqa: E731
        pits = []
        ins = {int(x) for x in by.index[by.pit_in.fillna(False).astype(bool)]} | {int(x) for x in lane[lane.code == code].lap}
        for lap in sorted(x for x in ins if 3 * x < len(t)):
            m = lane[(lane.code == code) & (lane.lap == lap)].pit_lane_s
            s = stop[(stop.driver_number == float(by.driver_number.iloc[0])) & (stop.lap_number == lap)] if not stop.empty else stop
            sec = float(m.iloc[0]) if len(m) and m.iloc[0] == m.iloc[0] else float(s.lane_s.iloc[0]) if len(s) and s.lane_s.iloc[0] == s.lane_s.iloc[0] else None
            if any(t[3 * lap - 1] - 5 <= a + d and a <= t[3 * lap] + 300 for a, d in cuts):   # parked under a red flag
                continue
            if sec is None or not 5 < sec < 90:                                       # repairs in the garage: back out in time for the next line
                if 3 * lap + 1 >= len(t):
                    continue
                sec = max(20.0, (t[3 * lap + 1] - t[3 * lap] - float(np.median(np.diff(t)[::3]))) / (1 - LANE_IN))
            still = float(s.stop_s.iloc[0]) if len(s) and s.stop_s.iloc[0] == s.stop_s.iloc[0] and 0 < s.stop_s.iloc[0] < 60 else None
            leaves = float(s.t_s.iloc[0]) - zero if len(s) and s.t_s.iloc[0] == s.t_s.iloc[0] else np.nan      # the feed stamps a stop when the car leaves the lane
            if not t[3 * lap] < leaves < t[3 * lap] + sec:
                leaves = t[3 * lap] + (1 - LANE_IN) * sec
            pits.append({"lap": lap, "a": leaves - sec, "b": leaves, "s": still})
            tyre = by.compound.get(lap + 1)
            events.append({"t": t[3 * lap], "k": "pit", "who": code, "text": f"{code} pits" + (f" for {str(tyre).lower()}s" if tyre in ("SOFT", "MEDIUM", "HARD", "INTERMEDIATE") else " for full wets" if tyre == "WET" else "")
                           + (f", {still:.1f} s stop" if still else "")})
        busy[code] = ins | {x + 1 for x in ins} | {int(x) for x in by.index[by.pit_out.fillna(False).astype(bool)]}
        usual[code] = float(np.median(np.diff(t[::3]))) if len(t) > 6 else np.inf
        why = r.reason_retired if r is not None and isinstance(r.reason_retired, str) else None
        out = done[code] < total and (why is not None or r is None or r.position != r.position or done[code] < num(r.laps or 0) - 1)
        if out:
            events.append({"t": t[-1], "k": "out", "who": code, "text": f"{code} is out" + (f": {why.lower()}" if why else "")})
        drivers.append({"code": code, "num": str(i.num) if i is not None else "", "name": str(i.full_name).title() if i is not None and isinstance(i.full_name, str) else code,
                        "team": str(i.team) if i is not None else "", "color": str(i.color) if i is not None and isinstance(i.color, str) else "#A2A2AB",
                        "grid": num(r.grid) if r is not None else None, "pos": num(r.position) if r is not None else None, "out": bool(out), "laps": done[code],
                        "gap": round(float(r.race_time_s - win), 3) if r is not None and r.race_time_s == r.race_time_s and win == win else None,
                        "t": t, "pits": pits, "tyre": "".join({"INTERMEDIATE": "I", "WET": "W", "SOFT": "S", "MEDIUM": "M", "HARD": "H"}.get(c, "-") for c in by.compound.reindex(range(1, len(t) // 3 + 2))),
                        "age": [num(v) or 0 for v in by.tyre_life.reindex(range(1, len(t) // 3 + 2))]})
    events += passes(T, busy, usual, [z for z in zones if z["k"] == "red"])
    for z in zones:
        name = {"sc": "Safety car", "vsc": "Virtual safety car", "red": "Red flag"}[z["k"]]
        events.append({"t": z["a"], "k": z["k"], "text": name if z["k"] != "red" else f"Red flag: race stopped for {max(1, round((z['b'] - z['a']) / 60))} min"})
        if z["b"] < end and z["k"] != "red" and not any(o is not z and o["a"] == z["b"] for o in zones):
            events.append({"t": z["b"], "k": "green", "text": f"{name} ends"})
    fast = laps[(laps.lap_number > 1) & laps.lap_time_s.notna()]
    if len(fast):
        f = fast.loc[fast.lap_time_s.idxmin()]
        if 3 * int(f.lap_number) < len(T.get(f.driver, [])):
            events.append({"t": T[f.driver][3 * int(f.lap_number)], "k": "fast", "who": f.driver,
                           "text": f"{f.driver} sets the fastest lap, {int(f.lap_time_s // 60)}:{f.lap_time_s % 60:06.3f}"})
    clock = squeeze(cuts)
    r2 = lambda t: round(clock(max(t, 0.0)), 2)  # noqa: E731
    for d in drivers:
        d["t"] = [r2(v) for v in d["t"]]
        for p in d["pits"]:
            p["a"], p["b"] = r2(p["a"]), r2(p["b"])
    for z in zones:
        z["a"], z["b"] = r2(z["a"]), r2(z["b"])
    for e in events:
        e["t"] = r2(e["t"])
    drivers.sort(key=lambda d: (d["pos"] is None, d["pos"] or 0, -d["laps"]))
    return {"id": f"{year}-{rnd}", "laps": total, "end": r2(end), "drivers": drivers, "zones": [z for z in zones if z["b"] > z["a"]],
            "events": sorted((e for e in events if e["t"] <= r2(end)), key=lambda e: e["t"]), "exact": not msg.empty,
            "stopped": [[r2(a), round(d / 60)] for a, d in cuts]}


def _has(table: str) -> bool:
    return D.q("select count(*) n from information_schema.tables where table_schema = 'raw' and table_name = ?", (table,)).n[0] > 0
