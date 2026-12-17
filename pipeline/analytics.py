"""Statistical models built on top of the dbt marts. Writes back into the `marts` schema.

driver_rating_history / driver_ratings  Teammate Elo: drivers are only compared with their own teammate
                                        (same car), quali and race separately; shared teammates chain the scale.
title_odds                              Monte Carlo championship simulation from every round of every season
                                        since 2014: chance of the title for each driver and team.
circuit_profiles                        Every circuit grouped into a type (k-means on speed, corners, street, length).
forecast_scores / forecast_backtest     Walk-forward backtest of the qualifying forecast since 2014, against a baseline.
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


# --------------------------------------------------------------------------- circuit types
CLUSTER_FEATURES = {"speed_index": 1.5, "turns_per_km": 1.0, "street": 1.0}
CLUSTER_K, MODERN_FROM = 5, 2000


def kmeans(X: np.ndarray, k: int, restarts: int = 25, iters: int = 100) -> np.ndarray:
    """Plain k-means with k-means++ starts; keeps the restart with the lowest inertia. Deterministic (seeded)."""
    g = np.random.default_rng(7)
    best, best_inertia = None, np.inf
    for _ in range(restarts):
        C = [X[g.integers(len(X))]]
        for _ in range(k - 1):
            d2 = np.min(((X[:, None, :] - np.array(C)[None]) ** 2).sum(-1), axis=1)
            C.append(X[g.choice(len(X), p=d2 / d2.sum())])
        C = np.array(C)
        for _ in range(iters):
            lab = ((X[:, None, :] - C[None]) ** 2).sum(-1).argmin(1)
            newC = np.array([X[lab == j].mean(0) if (lab == j).any() else C[j] for j in range(k)])
            if np.allclose(newC, C):
                break
            C = newC
        inertia = ((X - C[lab]) ** 2).sum()
        if inertia < best_inertia:
            best, best_inertia = lab, inertia
    return best


def circuit_profiles(con, k: int = CLUSTER_K) -> pd.DataFrame:
    """Group every circuit into a type from what its races looked like: how fast a pole lap is compared with the rest
    of that season's calendar, corners per km, street or permanent, lap length. Recent layouts weigh most: each
    feature is the median of the circuit's last eight Grands Prix."""
    r = con.sql("""
        select r.year, r.round, r.race_key, r.circuit_id, r.circuit_type, r.course_length_km, r.turns,
               r.course_length_km / q.best_s * 3600 as pole_kmh
        from staging.stg_races r join staging.stg_qualifying q on q.race_key = r.race_key and q.position = 1
        where q.best_s > 0 and r.course_length_km > 0""").df()
    r["speed_index"] = r.pole_kmh / r.groupby("year").pole_kmh.transform("median")
    r = r.sort_values("race_key")
    last = r.groupby("circuit_id").tail(8)
    f = last.groupby("circuit_id").agg(speed_index=("speed_index", "median"), pole_kmh_last=("pole_kmh", "last"),
                                       length_km=("course_length_km", "last"), turns=("turns", "last"),
                                       circuit_type=("circuit_type", "last"), last_year=("year", "max")).reset_index()
    f = f.merge(r.groupby("circuit_id").agg(grands_prix=("race_key", "count"), first_year=("year", "min")).reset_index(), on="circuit_id")
    f["turns_per_km"] = f.turns / f.length_km
    f["turns_per_km"] = f.turns_per_km.fillna(f.turns_per_km.median())
    f["street"] = (f.circuit_type == "STREET").astype(float)
    # cluster the circuits of the modern era, then place older circuits in the nearest group
    modern = f.last_year >= MODERN_FROM
    mu, sd = f.loc[modern, list(CLUSTER_FEATURES)].mean(), f.loc[modern, list(CLUSTER_FEATURES)].std().replace(0, 1)
    X = np.column_stack([(f[c] - mu[c]) / sd[c] * w for c, w in CLUSTER_FEATURES.items()])
    lab = kmeans(X[modern.to_numpy()], k)
    C = np.array([X[modern.to_numpy()][lab == j].mean(0) for j in range(k)])
    f["cluster"] = ((X[:, None, :] - C[None]) ** 2).sum(-1).argmin(1)
    f.loc[modern, "cluster"] = lab
    cen = f[modern].groupby("cluster").agg(street=("street", "mean"), speed=("speed_index", "mean"))
    names = {}
    for j, c in cen.iterrows():
        if c.street >= 0.5:
            names[j] = "Fast & low-drag" if c.speed >= 1.08 else "Tight street" if c.speed < 0.88 else "Street"
        else:
            names[j] = "High-speed permanent" if c.speed >= 1.04 else "Medium-speed permanent"
    dup = pd.Series(names).duplicated(keep=False)
    for j in dup[dup].index:  # two groups got the same name: tell them apart by speed
        names[j] += " (faster)" if cen.speed[j] >= cen.speed[[i for i in dup[dup].index]].median() else " (slower)"
    f["cluster_name"] = f.cluster.map(names)
    # telemetry character from the latest FastF1 qualifying at each circuit (2018+), descriptive only
    tel = con.sql("""
        with t as (select t.*, r.circuit_id from raw.ff1_telemetry t join staging.stg_races r on r.year = t.year and r.round = t.round
                   where t.session = 'Q'),
        latest as (select circuit_id, max(year * 100 + round) as k from t group by 1),
        pole as (select t.* from t join latest l on l.circuit_id = t.circuit_id and t.year * 100 + t.round = l.k
                 qualify lap_time_s = min(lap_time_s) over (partition by t.circuit_id))
        select circuit_id, avg(case when throttle >= 98 then 1.0 else 0.0 end) * 100 as full_throttle_pct,
               max(speed) as top_speed_kmh, avg(case when brake then 1.0 else 0.0 end) * 100 as braking_pct
        from pole group by 1""").df()
    f = f.merge(tel, on="circuit_id", how="left")
    meta = con.sql("select circuit_id, name, full_name, place, country, lat, lon from staging.stg_circuits").df()
    return meta.merge(f, on="circuit_id")


# --------------------------------------------------------------------------- qualifying forecast
FORM_RACES, TRACK_YEARS, TM_RACES = 6, 4, 12
WEIGHT_GRID = [(wt, wc) for wt in (0.0, 0.1, 0.2, 0.3) for wc in (0.0, 0.15, 0.3, 0.45, 0.6)]
TRAIN = (2014, 2021)          # weights are picked on these seasons; everything later is out-of-sample


class Forecaster:
    """Expected qualifying gap to pole per driver, using only races before the target. One object serves both
    the walk-forward backtest and the live next-race forecast, so the published accuracy is the real model's."""

    def __init__(self, con, circuits: pd.DataFrame):
        self.qg = con.sql("""select q.race_key, q.year, q.constructor_id, q.gap_to_pole_pct, r.circuit_id
                             from marts.quali_gap_by_race q join staging.stg_races r using (race_key)
                             where q.gap_to_pole_pct < 3 order by race_key""").df()
        self.qg["cluster"] = self.qg.circuit_id.map(circuits.set_index("circuit_id").cluster)
        self.h2h = con.sql("""select race_key, driver_id, quali_gap_raw from marts.teammate_h2h
                              where abs(quali_gap_raw) < 3 order by race_key""").df()
        self.cluster_of = circuits.set_index("circuit_id").cluster.to_dict()

    def components(self, race_key: int, year: int, circuit_id: str, lineup: pd.DataFrame) -> pd.DataFrame:
        past = self.qg[self.qg.race_key < race_key]
        recent = past.groupby("constructor_id").tail(FORM_RACES).groupby("constructor_id").gap_to_pole_pct.median().rename("recent_gap")
        track = past[(past.circuit_id == circuit_id) & (past.year >= year - TRACK_YEARS)] \
            .groupby("constructor_id").gap_to_pole_pct.median().rename("track_gap")
        cl = self.cluster_of.get(circuit_id)
        clus = past[(past.cluster == cl) & (past.year >= year - 1)].groupby("constructor_id").gap_to_pole_pct.median().rename("cluster_gap")
        hp = self.h2h[self.h2h.race_key < race_key]
        tm = hp.groupby("driver_id").tail(TM_RACES).groupby("driver_id").quali_gap_raw.median().rename("tm_gap")
        f = lineup.join(recent, on="constructor_id").join(track, on="constructor_id").join(clus, on="constructor_id").join(tm, on="driver_id")
        f["recent_gap"] = f.recent_gap.fillna(f.recent_gap.max() if f.recent_gap.notna().any() else 1.5)
        f["driver_adj"] = (f.tm_gap.fillna(0.15) / 2).clip(-0.4, 0.6)
        return f

    @staticmethod
    def predict(f: pd.DataFrame, w_track: float, w_cluster: float) -> pd.Series:
        num = f.recent_gap * (1 - w_track - w_cluster)
        den = pd.Series(1 - w_track - w_cluster, index=f.index)
        for col, w in (("track_gap", w_track), ("cluster_gap", w_cluster)):
            have = f[col].notna()
            num = num + np.where(have, w * f[col].fillna(0), 0)
            den = den + np.where(have, w, 0)
        gap = num / den + f.driver_adj
        return gap - gap.min()


def _score(pred_pos: np.ndarray, actual: np.ndarray) -> dict:
    n = len(actual)
    a, p = pd.Series(actual).rank().to_numpy(), pd.Series(pred_pos).rank().to_numpy()
    rho = 1 - 6 * ((a - p) ** 2).sum() / (n * (n * n - 1)) if n > 2 else np.nan
    top = lambda x, k: set(np.argsort(x)[:k])  # noqa: E731
    return {"spearman": rho, "mae_positions": float(np.abs(a - p).mean()), "pole_hit": int(np.argmin(p) == np.argmin(a)),
            "top3_hits": len(top(p, 3) & top(a, 3)), "top10_hits": len(top(p, 10) & top(a, 10)), "drivers": n}


def forecast_backtest(con, fc: Forecaster, first_year: int = 2014) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Walk forward through every Grand Prix since 2014: predict qualifying from earlier races only, then score it
    against the real result. Compared with a naive baseline (everyone repeats their previous qualifying position)."""
    races = con.sql(f"select race_key, year, round, circuit_id from staging.stg_races where year >= {first_year} order by race_key").df()
    quali = con.sql(f"""select race_key, driver_id, constructor_id, position from staging.stg_qualifying
                        where year >= {first_year - 1} and position is not null""").df()
    by_race = {k: g for k, g in quali.groupby("race_key")}
    keys = sorted(by_race)
    rows, comps = [], {}
    for r in races.itertuples():
        if r.race_key not in by_race:
            continue
        act = by_race[r.race_key].reset_index(drop=True)
        comps[r.race_key] = (r, act, fc.components(r.race_key, r.year, r.circuit_id, act[["driver_id", "constructor_id"]]))
    # pick weights on the training seasons
    train = {}
    for wt, wc in WEIGHT_GRID:
        sc = [_score(Forecaster.predict(f, wt, wc).rank(method="first").to_numpy(), act.position.to_numpy())["spearman"]
              for k, (r, act, f) in comps.items() if TRAIN[0] <= r.year <= TRAIN[1]]
        train[(wt, wc)] = float(np.nanmean(sc))
    w_track, w_cluster = max(train, key=train.get)
    form_only = (0.0, 0.0)
    detail = []
    for k, (r, act, f) in comps.items():
        prev_key = max([x for x in keys if x < k], default=None)
        prev = by_race[prev_key].set_index("driver_id").position if prev_key else pd.Series(dtype=float)
        naive = act.driver_id.map(prev).fillna(99).rank(method="first").to_numpy()
        variants = {"model": Forecaster.predict(f, w_track, w_cluster).rank(method="first").to_numpy(),
                    "form_only": Forecaster.predict(f, *form_only).rank(method="first").to_numpy(),
                    "last_race": naive}
        for name, pp in variants.items():
            rows.append({"race_key": k, "year": r.year, "round": r.round, "circuit_id": r.circuit_id, "model": name,
                         "out_of_sample": r.year > TRAIN[1], **_score(pp, act.position.to_numpy())})
        detail.append(act.assign(race_key=k, year=r.year, round=r.round, pred_position=variants["model"].astype(int),
                                 actual_position=act.position.rank(method="first").astype(int)))
    weights = {"w_track": w_track, "w_cluster": w_cluster, "w_form": 1 - w_track - w_cluster,
               "train_spearman": train[(w_track, w_cluster)], "train_form_only_spearman": train[form_only],
               "train_from": TRAIN[0], "train_to": TRAIN[1]}
    return pd.DataFrame(rows), pd.concat(detail, ignore_index=True)[
        ["race_key", "year", "round", "driver_id", "constructor_id", "pred_position", "actual_position"]], weights


def next_race_forecast(con, fc: Forecaster, weights: dict) -> pd.DataFrame:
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
    f = fc.components(int(n.race_key), int(n.year), n.circuit_id, lineup.reset_index(drop=True))
    f["pred_gap_pct"] = Forecaster.predict(f, weights["w_track"], weights["w_cluster"])
    f = f.merge(con.sql("select driver_id, rating from marts.driver_ratings").df(), on="driver_id", how="left")
    f = f.sort_values("pred_gap_pct").reset_index(drop=True)
    f["pred_position"] = np.arange(1, len(f) + 1)
    f["year"], f["round"], f["race_slug"], f["race_date"], f["circuit_id"] = int(n.year), int(n["round"]), n.race_slug, n.race_date, n.circuit_id
    return f[["year", "round", "race_slug", "race_date", "circuit_id", "pred_position", "driver_id", "constructor_id",
              "pred_gap_pct", "recent_gap", "track_gap", "cluster_gap", "tm_gap", "rating"]]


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
    circ = circuit_profiles(con)
    con.register("cp", circ)
    con.execute("CREATE OR REPLACE TABLE marts.circuit_profiles AS SELECT * FROM cp")
    forecaster = Forecaster(con, circ)
    scores, detail, weights = forecast_backtest(con, forecaster)
    con.register("bs", scores); con.register("bd", detail); con.register("bw", pd.DataFrame([weights]))
    con.execute("CREATE OR REPLACE TABLE marts.forecast_scores AS SELECT * FROM bs")
    con.execute("CREATE OR REPLACE TABLE marts.forecast_backtest AS SELECT * FROM bd")
    con.execute("CREATE OR REPLACE TABLE marts.forecast_weights AS SELECT * FROM bw")
    fc = next_race_forecast(con, forecaster, weights)
    if not fc.empty:
        con.register("f", fc)
        con.execute("""CREATE OR REPLACE TABLE marts.next_race_forecast AS
                       SELECT f.*, d.name AS driver_name, d.abbreviation AS driver_code, c.name AS constructor_name, c.color
                       FROM f LEFT JOIN staging.stg_drivers d USING (driver_id) LEFT JOIN staging.stg_constructors c USING (constructor_id)""")
    con.close()
    return {"ratings": len(cur), "rating_points": len(hist), "title_odds_rows": len(odds), "forecast_rows": len(fc),
            "circuits": len(circ), "backtest_races": int(scores.race_key.nunique()), "weights": weights,
            "seconds": round(time.time() - t0, 1)}


if __name__ == "__main__":
    print(run())
