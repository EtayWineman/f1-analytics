"""Statistical models built on top of the dbt marts. Writes back into the `marts` schema.

driver_rating_history / driver_ratings  Teammate Elo: drivers are only compared with their own teammate
                                        (same car), quali and race separately; shared teammates chain the scale.
title_odds                              Monte Carlo championship simulation from every round of every season
                                        since 2014: chance of the title for each driver and team.
next_race_forecast                      Predicted qualifying order for the next Grand Prix on the calendar.
"""
from __future__ import annotations

import json
import time

import duckdb
import numpy as np
import pandas as pd

from config import WAREHOUSE

K_QUALI, K_RACE, START = 12.0, 10.0, 1500.0
POINTS = np.array([25, 18, 15, 12, 10, 8, 6, 4, 2, 1] + [0] * 30, dtype=float)
SIMS = 4000
FORM_SWING = 0.35
rng = np.random.default_rng(2026)


# --------------------------------------------------------------------------- ratings
def ratings(con) -> tuple[pd.DataFrame, pd.DataFrame]:
    h = con.sql("""
        select year, round, race_key, driver_id, teammate_id, quali_ahead, race_ahead
        from marts.teammate_h2h where driver_id < teammate_id order by race_key
    """).df()
    mech = set(map(tuple, con.sql("select race_key, driver_id from marts.fct_results where session='R' and mechanical_dnf").df().values))
    R: dict[str, float] = {}
    n: dict[str, int] = {}
    hist = []
    for rk, g in h.groupby("race_key", sort=True):
        for r in g.itertuples():
            a, b = r.driver_id, r.teammate_id
            ra, rb = R.get(a, START), R.get(b, START)
            e = 1 / (1 + 10 ** ((rb - ra) / 400))
            delta = 0.0
            if pd.notna(r.quali_ahead):
                delta += K_QUALI * ((1.0 if r.quali_ahead else 0.0) - e)
            if pd.notna(r.race_ahead) and (rk, a) not in mech and (rk, b) not in mech:
                delta += K_RACE * ((1.0 if r.race_ahead else 0.0) - e)
            # newcomers move faster until they have a track record
            ka = 1.6 if n.get(a, 0) < 20 else 1.0
            kb = 1.6 if n.get(b, 0) < 20 else 1.0
            R[a], R[b] = ra + delta * ka, rb - delta * kb
            n[a], n[b] = n.get(a, 0) + 1, n.get(b, 0) + 1
        for d in set(g.driver_id) | set(g.teammate_id):
            hist.append((int(g.year.iloc[0]), int(g["round"].iloc[0]), int(rk), d, R[d]))
    hist = pd.DataFrame(hist, columns=["year", "round", "race_key", "driver_id", "rating"])
    cur = hist.sort_values("race_key").groupby("driver_id").agg(
        rating=("rating", "last"), peak_rating=("rating", "max"), last_race_key=("race_key", "max"), comparisons=("rating", "size")).reset_index()
    peak_year = hist.loc[hist.groupby("driver_id").rating.idxmax(), ["driver_id", "year"]].rename(columns={"year": "peak_year"})
    cur = cur.merge(peak_year, on="driver_id")
    cur["comparisons"] = cur.driver_id.map(n)
    return hist, cur


# --------------------------------------------------------------------------- title odds
def simulate_from(points_now: np.ndarray, strength: np.ndarray, races_left: int) -> np.ndarray:
    """Plackett-Luce finishing orders via the Gumbel trick; returns P(title) per driver."""
    if races_left <= 0:
        p = np.zeros(len(points_now)); p[np.argmax(points_now)] = 1.0
        return p
    g = rng.gumbel(size=(SIMS, races_left, len(points_now)))
    # each simulated season also gets its own form swing per driver (upgrades, slumps, injuries)
    swing = rng.normal(0, FORM_SWING, size=(SIMS, 1, len(points_now)))
    order = np.argsort(-(strength[None, None, :] + swing + g), axis=2)  # finishing order per sim and race
    pts = np.zeros((SIMS, len(points_now)))
    ranks = np.empty_like(order)
    np.put_along_axis(ranks, order, np.arange(len(points_now))[None, None, :], axis=2)
    pts += POINTS[ranks].sum(axis=1)
    total = pts + points_now[None, :]
    winners = np.argmax(total + rng.random(total.shape) * 1e-6, axis=1)
    return np.bincount(winners, minlength=len(points_now)) / SIMS


def title_odds(con, first_year: int = 2014) -> pd.DataFrame:
    sp = con.sql(f"select year, round, kind, entity_id, points from marts.standings_progress where year >= {first_year}").df()
    res = con.sql(f"""select year, round, driver_id, constructor_id, points from marts.fct_results
                      where year >= {first_year}""").df()
    cal = con.sql(f"select year, max(round) as rounds from marts.fct_results where session='R' and year >= {first_year} group by 1").df()
    planned = con.sql(f"select year, count(*) as planned from staging.stg_races where year >= {first_year} group by 1").df()
    cal = cal.merge(planned, on="year")
    out = []
    for yr in cal.itertuples():
        for kind, key in [("driver", "driver_id"), ("constructor", "constructor_id")]:
            pts_round = res[res.year == yr.year].groupby(["round", key]).points.sum().unstack(fill_value=0).sort_index()
            ents = list(pts_round.columns)
            cum = pts_round.cumsum()
            for rd in range(1, yr.rounds + 1):
                if rd not in cum.index:
                    continue
                now = cum.loc[rd].to_numpy(float)
                recent = pts_round.loc[max(1, rd - 7):rd].mean().to_numpy(float)   # form over the last 8 rounds
                season = pts_round.loc[1:rd].mean().to_numpy(float)
                form = 0.65 * recent + 0.35 * season
                scale = 2.0 if kind == "driver" else 1.0
                strength = np.log((form / scale) + 0.8) * 1.1
                left = int(yr.planned) - rd
                if kind == "constructor":   # two cars: simulate each team as one entrant scoring ~ its average
                    p = simulate_team(now, form, left)
                else:
                    p = simulate_from(now, strength, left)
                for e, prob, pn in zip(ents, p, now):
                    if prob > 0 or pn == now.max():
                        out.append((yr.year, rd, kind, e, float(prob), float(pn), left))
    return pd.DataFrame(out, columns=["year", "round", "kind", "entity_id", "p_title", "points", "races_left"])


def simulate_team(points_now: np.ndarray, form: np.ndarray, races_left: int) -> np.ndarray:
    if races_left <= 0:
        p = np.zeros(len(points_now)); p[np.argmax(points_now)] = 1.0
        return p
    sd = np.maximum(8.0, 0.55 * form)                     # weekend-to-weekend spread of team scores
    draws = rng.normal(form[None, None, :], sd[None, None, :], size=(SIMS, races_left, len(form))).clip(min=0).sum(axis=1)
    total = draws + points_now[None, :]
    return np.bincount(np.argmax(total, axis=1), minlength=len(form)) / SIMS


# --------------------------------------------------------------------------- next race forecast
def next_race_forecast(con) -> pd.DataFrame:
    nxt = con.sql("""
        select r.* from staging.stg_races r
        where not exists (select 1 from marts.fct_results f where f.race_key = r.race_key)
          and r.race_date >= (select max(race_date) from marts.fct_results)
        order by r.race_date limit 1""").df()
    if nxt.empty:
        return pd.DataFrame()
    n = nxt.iloc[0]
    # line-ups for the next race: the season's entry list if published, else last race's grid
    ent = con.sql(f"select constructorId as constructor_id, drivers from raw.f1db_season_entrants where year = {int(n.year)}").df()
    rows = []
    for e in ent.itertuples():
        for d in json.loads(e.drivers or "[]"):
            if not d.get("testDriver"):
                rows.append((e.constructor_id, d["driverId"]))
    lineup = pd.DataFrame(rows, columns=["constructor_id", "driver_id"]).drop_duplicates("driver_id")
    if lineup.empty:
        lineup = con.sql("select constructor_id, driver_id from marts.fct_results where session='R' and race_key = (select max(race_key) from marts.fct_results)").df()
    team_form = con.sql("""
        with g as (select *, row_number() over (partition by constructor_id order by race_key desc) as k
                   from marts.quali_gap_by_race where gap_to_pole_pct < 3)
        select constructor_id, median(gap_to_pole_pct) as recent_gap from g where k <= 6 group by 1""").df()
    track = con.sql(f"""
        select q.constructor_id, median(q.gap_to_pole_pct) as track_gap
        from marts.quali_gap_by_race q join staging.stg_races r using (race_key)
        where r.circuit_id = '{n.circuit_id}' and q.year >= {int(n.year) - 4} and q.gap_to_pole_pct < 3 group by 1""").df()
    drv = con.sql("""
        with h as (select *, row_number() over (partition by driver_id order by race_key desc) as k
                   from marts.teammate_h2h where abs(quali_gap_raw) < 3)
        select driver_id, median(quali_gap_raw) as tm_gap from h where k <= 12 group by 1""").df()
    rating = con.sql("select driver_id, rating from marts.driver_ratings").df()
    f = lineup.merge(team_form, on="constructor_id", how="left").merge(track, on="constructor_id", how="left") \
              .merge(drv, on="driver_id", how="left").merge(rating, on="driver_id", how="left")
    f["recent_gap"] = f.recent_gap.fillna(f.recent_gap.max())
    f["team_gap"] = np.where(f.track_gap.notna(), 0.7 * f.recent_gap + 0.3 * f.track_gap, f.recent_gap)
    # a driver's half of the team gap: positive tm_gap means slower than his teammate
    f["driver_adj"] = (f.tm_gap.fillna(0.15) / 2).clip(-0.4, 0.6)
    f["pred_gap_pct"] = f.team_gap + f.driver_adj
    f["pred_gap_pct"] -= f.pred_gap_pct.min()
    f = f.sort_values("pred_gap_pct").reset_index(drop=True)
    f["pred_position"] = np.arange(1, len(f) + 1)
    f["year"], f["round"], f["race_slug"], f["race_date"], f["circuit_id"] = int(n.year), int(n["round"]), n.race_slug, n.race_date, n.circuit_id
    return f[["year", "round", "race_slug", "race_date", "circuit_id", "pred_position", "driver_id", "constructor_id",
              "pred_gap_pct", "recent_gap", "track_gap", "tm_gap", "rating"]]


def run() -> dict:
    t0 = time.time()
    con = duckdb.connect(str(WAREHOUSE))
    hist, cur = ratings(con)
    con.register("h", hist); con.register("c", cur)
    con.execute("CREATE OR REPLACE TABLE marts.driver_rating_history AS SELECT * FROM h")
    con.execute("""CREATE OR REPLACE TABLE marts.driver_ratings AS
                   SELECT c.*, d.driver_name, d.team_color, d.last_season FROM c LEFT JOIN marts.driver_career d USING (driver_id)""")
    odds = title_odds(con)
    con.register("o", odds)
    con.execute("CREATE OR REPLACE TABLE marts.title_odds AS SELECT * FROM o")
    fc = next_race_forecast(con)
    if not fc.empty:
        con.register("f", fc)
        con.execute("""CREATE OR REPLACE TABLE marts.next_race_forecast AS
                       SELECT f.*, d.name AS driver_name, d.abbreviation AS driver_code, c.name AS constructor_name, c.color
                       FROM f LEFT JOIN staging.stg_drivers d USING (driver_id) LEFT JOIN staging.stg_constructors c USING (constructor_id)""")
    con.close()
    return {"ratings": len(cur), "rating_points": len(hist), "title_odds_rows": len(odds), "forecast_rows": len(fc),
            "seconds": round(time.time() - t0, 1)}


if __name__ == "__main__":
    print(run())
