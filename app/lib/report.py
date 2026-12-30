"""The race report: what decided a Grand Prix, worked out from timing data and results. Every sentence states something measured;
nothing is guessed about why a driver did what he did."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from lib import data as D, race3d

TYRE = {"S": "Soft", "M": "Medium", "H": "Hard", "I": "Intermediate", "W": "Full wet"}


def races() -> pd.DataFrame:
    """Every Grand Prix with both results and lap data, newest first."""
    return D.q("""select distinct f.year, f.round, f.official_name, f.race_date, c.name as circuit, c.country from marts.fct_results f
                  join (select distinct year, round from raw.ff1_laps where session = 'R') l on l.year = f.year and l.round = f.round
                  left join staging.stg_circuits c on c.circuit_id = f.circuit_id
                  where f.session = 'R' order by f.year desc, f.round desc""")


def positions(drivers: list[dict]) -> list[dict]:
    """Running order at the end of every lap: [{code: position}], index 0 is the grid."""
    out = [{d["code"]: d["grid"] for d in drivers if d["grid"]}]
    for lap in range(1, max(len(d["t"]) // 3 for d in drivers) + 1):
        on = sorted((d for d in drivers if len(d["t"]) > 3 * lap), key=lambda d: d["t"][3 * lap])
        if not on:
            break
        out.append({d["code"]: i for i, d in enumerate(on, 1)})
    return out


def lead_moments(P: list[dict], drivers: dict, events: list[dict], lap_of, last: dict, winner: str) -> tuple[list[dict], list[str]]:
    """Who led each lap, and how the lead changed hands."""
    leader = [next(c for c, p in row.items() if p == 1) if 1 in row.values() else None for row in P]
    out = []
    final = max((i for i in range(1, len(leader)) if leader[i] == winner and leader[i - 1] != winner), default=None)
    for lap in range(1, len(leader)):
        new, old = leader[lap], leader[lap - 1]
        if new == old or not new or not old:
            continue
        t = drivers[new]["t"][3 * lap]
        good = "for good" if lap == final and all(x == winner for x in leader[lap:]) else ""
        if lap == 1:
            out.append({"t": 0.0, "lap": 1, "w": 8, "who": new, "text": f"{last[new]} takes the lead from pole-sitter {last[old]} on the opening lap"})
            continue
        hit = next((e for e in events if e["k"] == "pass" and e["who"] == new and e.get("pos") == 1 and lap_of(e["t"]) in (lap, lap - 1)), None)
        stops = {p["lap"] for p in drivers[old]["pits"]}
        if hit:
            out.append({"t": hit["t"] - 5, "lap": lap, "w": 10 if good else 7, "who": new, "text": f"{last[new]} passes {last[hit['on']]} for the lead" + (" and keeps it to the finish" if good else "")})
        elif stops & {lap, lap - 1}:
            out.append({"t": t - 20, "lap": lap, "w": 9 if good else 2, "who": new, "text": f"{last[new]} takes the lead {'for good ' if good else ''}as {last[old]} pits"})
        elif drivers[old]["out"] and len(drivers[old]["t"]) // 3 <= lap:
            out.append({"t": t - 20, "lap": lap, "w": 10, "who": new, "text": f"{last[old]} drops out of the lead and {last[new]} takes over"})
        else:
            out.append({"t": t - 20, "lap": lap, "w": 8 if good else 4, "who": new, "text": f"{last[new]} takes the lead from {last[old]}" + (" and keeps it to the finish" if good else "")})
    return out, leader[1:]


def stop_gains(P: list[dict], drivers: list[dict], passed: set) -> list[dict]:
    """Places won through pit timing: B was ahead before either stopped, A was ahead once both had, and A never passed B on track.
    Only stops within ten laps of each other count, and only cars that were already close (three places apart at most)."""
    out = []
    for a in drivers:
        for b in drivers:
            if a is b or (a["code"], b["code"]) in passed or (b["code"], a["code"]) in passed:
                continue
            for x in a["pits"]:
                y = min(b["pits"], key=lambda p: abs(p["lap"] - x["lap"]), default=None)
                if y is None or y["lap"] == x["lap"] or abs(y["lap"] - x["lap"]) > 10:
                    continue
                i, j = min(x["lap"], y["lap"]) - 1, max(x["lap"], y["lap"]) + 1
                if i < 1 or j >= len(P) or any(i < p["lap"] <= j for d, own in ((a, x), (b, y)) for p in d["pits"] if p is not own):
                    continue
                pa, pb, qa, qb = P[i].get(a["code"]), P[i].get(b["code"]), P[j].get(a["code"]), P[j].get(b["code"])
                if None not in (pa, pb, qa, qb) and 0 < pa - pb <= 3 and qa < qb:
                    out.append({"a": a["code"], "b": b["code"], "first": x["lap"] < y["lap"], "laps": abs(y["lap"] - x["lap"]), "lap": j, "pos": qa})
    seen, best = set(), []
    for g in sorted(out, key=lambda g: g["pos"]):
        if (g["a"], g["b"]) not in seen:
            seen.add((g["a"], g["b"]))
            best.append(g)
    return best


def stints(tyres: str, ages: list[int], laps: int, pits: list[dict]) -> list[tuple[str, int]]:
    """[(compound, laps)]: a new stint starts at a stop, or when the tires change under a red flag (another compound,
    or a tire that is suddenly younger)."""
    cut = {p["lap"] for p in pits}
    out: list[list] = []
    for lap in range(1, laps + 1):
        c = tyres[lap - 1] if lap <= len(tyres) else "-"
        younger = 1 < lap <= len(ages) and 0 < ages[lap - 1] < ages[lap - 2]
        if out and lap - 1 not in cut and (c == out[-1][0] or c == "-") and not younger:
            out[-1][1] += 1
        else:
            out.append([c, 1])
    return [(c, n) for c, n in out]


@st.cache_data(ttl=D.KEEP_S, show_spinner=False)
def report(year: int, rnd: int) -> dict | None:
    race = race3d.race(year, rnd)
    res = D.q("""select position, position_text, driver_id, driver_name as name, driver_code as code, constructor_name as team, constructor_color as color, grid, laps, points,
                        race_time_s, reason_retired, race_key from marts.fct_results where year = ? and round = ? and session = 'R' order by position nulls last, laps desc""", (year, rnd))
    if race is None or res.empty or res.position.isna().all():
        return None
    res = res.drop_duplicates("code")
    info = res.set_index("code")
    name = {d["code"]: info.name[d["code"]] if d["code"] in info.index else d["name"] for d in race["drivers"]}
    last = {c: n.split(" ", 1)[-1] for c, n in name.items()}
    color = {d["code"]: info.color[d["code"]] if d["code"] in info.index and isinstance(info.color[d["code"]], str) else d["color"] for d in race["drivers"]}
    by, events, total = {d["code"]: d for d in race["drivers"]}, race["events"], race["laps"]
    first = [d for d in race["drivers"] if d["laps"] == total][0]
    ends = np.array([min(d["t"][3 * i] for d in race["drivers"] if len(d["t"]) > 3 * i) for i in range(1, max(len(d["t"]) // 3 for d in race["drivers"]) + 1)])
    lap_of = lambda t: int(min(np.searchsorted(ends, t, side="right") + 1, total))  # noqa: E731
    P = positions(race["drivers"])
    win, second = res.iloc[0], res.iloc[1]
    W = win.code if win.code in by else first["code"]
    M, leader = lead_moments(P, by, events, lap_of, last, W)
    led = pd.Series([x for x in leader if x]).value_counts()
    passes = [e for e in events if e["k"] == "pass"]

    # ---- moments
    one = [(P[0][c] - P[1][c], c) for c in P[1] if c in P[0]] if len(P) > 1 else []
    if one and max(one)[0] >= 4:
        g, c = max(one)
        M.append({"t": 0.0, "lap": 1, "w": 5, "who": c, "text": f"{last[c]} gains {g} places on the opening lap, P{P[0][c]} to P{P[1][c]}"})
    for e in events:
        lap = lap_of(e["t"])
        if e["k"] in ("sc", "vsc", "red"):
            M.append({"t": e["t"] - 5, "lap": lap, "w": 9 if e["k"] == "red" else 6 if e["k"] == "sc" else 3, "who": None, "text": e["text"], "k": e["k"]})
        elif e["k"] == "out" and e.get("who") in by:
            c = e["who"]
            n = len(by[c]["t"]) // 3
            ran = P[min(n, len(P) - 1)].get(c) or by[c]["grid"] or 99
            why = info.reason_retired.get(c)
            if ran <= 6:
                M.append({"t": e["t"] - 15, "lap": lap, "w": 9 - ran * 0.5, "who": c, "text": f"{last[c]} retires from P{ran}" + (f" ({why.lower()})" if isinstance(why, str) else "")})
        elif e["k"] == "pass" and e["pos"] in (2, 3) and lap > total * 0.6:
            M.append({"t": e["t"] - 5, "lap": lap, "w": 6 if e["pos"] == 2 else 5, "who": e["who"], "text": f"{last[e['who']]} passes {last[e['on']]} for {'second' if e['pos'] == 2 else 'third'}"})
    road = sorted((d for d in race["drivers"] if not d["out"] and d["laps"] >= total - 6), key=lambda d: (-d["laps"], d["t"][-1]))
    fined = {e["who"] for e in events if e["k"] == "penalty"}
    for i, d in enumerate(road, 1):
        c, off = d["code"], d["pos"]
        text = str(info.position_text.get(c, ""))
        if text in ("DSQ", "EX") and i <= 12:
            M.append({"t": race["end"], "lap": total, "w": 9, "who": c, "text": f"{last[c]} crosses the line P{i} and is disqualified after the race"})
        elif off and off > i and c in fined and i <= 10:
            M.append({"t": race["end"], "lap": total, "w": 8 if i <= 5 else 5, "who": c, "text": f"{last[c]} crosses the line P{i} but drops to P{off} with a time penalty"})
    keep = sorted(sorted(M, key=lambda m: -m["w"])[:9], key=lambda m: (m["lap"], m["t"]))

    # ---- movers
    fin = res[res.position.notna() & (res.grid > 0) & res.code.isin(by)]
    movers = []
    for r in fin.itertuples():
        movers.append({"code": r.code, "name": r.name, "color": color[r.code], "from": int(r.grid), "to": int(r.position), "gain": int(r.grid - r.position),
                       "passes": sum(e["who"] == r.code for e in passes), "stops": len(by[r.code]["pits"])})
    up = sorted((m for m in movers if m["gain"] > 0), key=lambda m: (-m["gain"], m["to"]))[:5]
    down = sorted((m for m in movers if m["gain"] < 0), key=lambda m: (m["gain"], m["from"]))[:5]

    # ---- strategy
    plan = []
    for r in res[res.position.notna()].itertuples():
        if r.code in by:
            d = by[r.code]
            plan.append({"code": r.code, "pos": int(r.position), "gain": int(r.grid - r.position) if r.grid and r.grid == r.grid else None, "stints": stints(d["tyre"], d["age"], d["laps"], d["pits"])})
    gains = [g for g in stop_gains(P, [d for d in race["drivers"] if not d["out"]], {(e["who"], e["on"]) for e in passes}) if by[g["a"]]["pos"] and by[g["a"]]["pos"] <= 10][:4]
    best = [(p["s"], d["code"], p["lap"]) for d in race["drivers"] for p in d["pits"] if p["s"] and p["s"] > 1.7]

    # ---- pace: median clean lap of everyone who finished on the lead lap or one behind
    lap = D.q("select driver, lap_time_s, compound from staging.stg_ff1_laps where year = ? and round = ? and session = 'R' and clean_lap", (year, rnd))
    lap = lap[lap.driver.isin([p["code"] for p in plan])]
    n = lap.groupby("driver").lap_time_s.agg(["median", "count"])
    n = n[n["count"] >= max(10, total * 0.3)]["median"].sort_values()
    pace = [{"code": c, "gap": float(v - n.iloc[0])} for c, v in n.head(10).items()]

    # ---- forecast against the real qualifying
    fc = D.q("select driver_id, pred_position as pred, actual_position as real from marts.forecast_backtest where year = ? and round = ? order by actual_position", (year, rnd))
    sc = D.q("select spearman, mae_positions as mae, pole_hit from marts.forecast_scores where year = ? and round = ? and model = 'model'", (year, rnd))
    avg = D.q("select avg(spearman) a from marts.forecast_scores where model = 'model' and out_of_sample").a[0]
    ids = res.set_index("driver_id")
    forecast = None
    if len(fc) and len(sc):
        fc = fc[fc.driver_id.isin(ids.index)]
        forecast = {"rows": [{"code": ids.code[r.driver_id], "name": ids.name[r.driver_id], "color": ids.color[r.driver_id], "pred": int(r.pred), "real": int(r.real)} for r in fc.itertuples()],
                    "rho": float(sc.spearman[0]), "mae": float(sc.mae[0]), "pole": bool(sc.pole_hit[0]), "avg": float(avg)}

    # ---- championship
    st_ = D.q("select round, entity_id as id, name, color, position, points from marts.standings_progress where year = ? and kind = 'driver' and round <= ?", (year, rnd))
    odds = D.q("select round, entity_id as id, p_title as p from marts.title_odds where year = ? and kind = 'driver' and round in (?, ?)", (year, rnd, rnd - 1))
    now, before = st_[st_["round"] == rnd], st_[st_["round"] == rnd - 1].set_index("id")
    table = []
    for r in now.sort_values("position").head(6).itertuples():
        o = odds[odds.id == r.id].set_index("round").p
        table.append({"name": r.name, "color": r.color, "pos": int(r.position), "points": float(r.points), "was": int(before.position[r.id]) if r.id in before.index and before.position[r.id] == before.position[r.id] else None,
                      "odds": float(o[rnd]) if rnd in o.index else None, "odds0": float(o[rnd - 1]) if rnd - 1 in o.index else None})
    rounds = int(D.q("select count(*) n from staging.stg_races where year = ?", (year,)).n[0])

    margin = float(second.race_time_s - win.race_time_s) if second.race_time_s == second.race_time_s else None
    wl, sl = win["name"].split(" ", 1)[-1], second["name"].split(" ", 1)[-1]
    k0 = int(led.get(W, 0))
    grid = int(win.grid) if win.grid and win.grid == win.grid else 0
    if margin is not None and margin < 5:
        head = f"{wl} beats {sl} by {margin:.1f} second{'' if f'{margin:.1f}' == '1.0' else 's'}"
    elif grid >= 4:
        head = f"{wl} wins from P{grid}"
    elif k0 >= total:
        head = f"{wl} leads every lap"
    else:
        won = next((m["lap"] for m in reversed(M) if m["who"] == W and ("for good" in m["text"] or "to the finish" in m["text"] or (m["lap"] == 1 and "takes the lead" in m["text"]))), None)
        if k0 > 0.6 * total:                              # in control apart from pit stops: the late lead change decided nothing
            won = None
        head = f"{wl} takes the lead for good on lap {won}" if won and won > 1 else f"{wl} wins by {margin:.0f} seconds" if margin is not None else f"{wl} wins"
    neutral = any(z["k"] in ("sc", "red") for z in race["zones"])
    intro = f"{win['name']} won " + (f"from P{int(win.grid)} on the grid" if win.grid and win.grid == win.grid and win.grid > 1 else "from pole position" if win.grid == 1 else "from the pit lane")
    intro += f", {margin:.1f} seconds ahead of {second['name']}" if margin is not None else f", with {second['name']} second"
    if len(res) > 2 and res.position.iloc[2] == 3:
        intro += f", with {res.name.iloc[2]} third"
    k = int(led.get(W, 0))
    intro += f". {wl} led " + (f"all {total} laps" if k >= total else f"{k} of the {total} laps") + "."
    if len(leader):
        other = [c for c in led.index if c != W]
        if other and led[other[0]] > k:
            intro += f" {last[other[0]]} led the most, {int(led[other[0]])} laps."
    return {"year": year, "round": rnd, "event": None, "head": head, "intro": intro, "winner": {"name": win["name"], "color": color.get(W, "#A2A2AB"), "team": win.team, "code": W},
            "margin": margin, "laps": total, "leaders": leader, "changes": sum(1 for a, b in zip(leader, leader[1:]) if a and b and a != b),
            "zones": [{"k": z["k"], "a": lap_of(z["a"]), "b": lap_of(z["b"])} for z in race["zones"]], "neutral": neutral,
            "passes": len(passes), "stops": sum(len(d["pits"]) for d in race["drivers"]), "outs": sum(d["out"] for d in race["drivers"]),
            "last": last, "color": color, "moments": keep, "up": up, "down": down, "plan": plan, "gains": gains,
            "quick": min(best) if best else None, "pace": pace, "forecast": forecast, "table": table, "left": rounds - rnd}
