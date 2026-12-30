"""Smoke tests: every page renders without exceptions, including compare modes and older seasons."""
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

os.environ.setdefault("F1_OFFLINE", "1")
APP = "../app/main.py"
PAGES = ["views/home.py", "views/season.py", "views/report.py", "views/drivers.py", "views/teams.py", "views/race.py", "views/lab.py", "views/circuits.py", "views/ratings.py", "views/strategy.py", "views/about.py"]


def run(page, setup=None, **address):
    """Open a page (only the open tab is built, so pass tab=... to test another one)."""
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    at.switch_page(page)
    for k, v in address.items():
        at.query_params[k] = v
    at.run()
    if setup:
        setup(at)
        at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


@pytest.mark.parametrize("page", PAGES)
def test_pages_render(page):
    run(page)


TABS = {"race": ["results", "qualifying", "lap-chart-gaps", "strategy-pace", "telemetry", "weekend"],
        "strategy": ["car-development", "speed-profile", "tire-degradation", "pit-crews", "reliability", "weather"],
        "circuits": ["track-types", "car-vs-track-type", "circuit-profile"], "season": ["drivers-championship", "constructors-championship"],
        "ratings": ["driver-ratings", "title-odds", "next-race-forecast", "forecast-scorecard"],
        "teams": ["history", "season-detail", "reliability-pit-crew", "drivers"], "drivers": ["career", "teammates", "season-detail", "rating"]}
COMPARE = {"drivers": ["head-to-head", "careers-side-by-side", "ratings"], "teams": ["results", "pace", "reliability-pit-crew"]}


@pytest.mark.parametrize("page,view,tab", [(p, None, t) for p, ts in TABS.items() for t in ts] + [(p, "compare", t) for p, ts in COMPARE.items() for t in ts])
def test_every_tab(page, view, tab):
    from lib import links
    at = run(f"views/{page}.py", tab=tab, **({"view": view} if view else {}))
    assert links.slug(at.session_state[at.session_state["_links_run"]["tab"][0]]) == tab


def test_a_closed_tab_keeps_its_selection():
    at = run("views/strategy.py")
    at.toggle(key="sc_smooth").set_value(False).run()
    at.session_state["sc_tab"] = "Weather"
    at.run()
    assert not [t for t in at.toggle if t.key == "sc_smooth"]          # the closed tab is not built...
    at.session_state["sc_tab"] = "Car development"
    at.run()
    assert at.toggle(key="sc_smooth").value is False and not at.exception   # ...and comes back as it was left


def test_drivers_compare():
    run("views/drivers.py", lambda at: at.radio(key="drv_mode").set_value("Compare"))


def test_drivers_compare_four_alltime():
    def s(at):
        at.radio(key="drv_mode").set_value("Compare")
        at.selectbox(key="drv_scope").set_value("All drivers")
        at.run()
        at.multiselect(key="drv_many").set_value(["ayrton-senna", "alain-prost", "michael-schumacher", "max-verstappen"])
    run("views/drivers.py", s)


def test_driver_historic():
    def s(at):
        at.selectbox(key="drv_scope").set_value("All drivers")
        at.run()
        at.selectbox(key="drv_one").set_value("juan-manuel-fangio")
    run("views/drivers.py", s)


def test_teams_compare():
    run("views/teams.py", lambda at: at.radio(key="team_mode").set_value("Compare"))


def test_team_historic():
    def s(at):
        at.selectbox(key="team_scope").set_value("All teams")
        at.run()
        at.selectbox(key="team_one").set_value("lotus")
    run("views/teams.py", s)


@pytest.mark.parametrize("year,rnd", [(1950, 1), (1988, 16), (2021, 22)])
def test_race_old_seasons(year, rnd):
    def s(at):
        at.selectbox(key="race_year").set_value(year)
        at.run()
        at.selectbox(key="race_round").set_value(rnd)
    run("views/race.py", s)


@pytest.mark.parametrize("year", [1960, 2005, 2021])
def test_season_and_strategy_years(year):
    run("views/season.py", lambda at: at.selectbox(key="season_year").set_value(year))
    run("views/strategy.py", lambda at: at.selectbox(key="sc_year").set_value(year))


def test_ratings_views():
    run("views/ratings.py", lambda at: at.radio(key="rt_view").set_value("All-time peak"))
    run("views/ratings.py", lambda at: at.selectbox(key="to_year").set_value(2021), tab="title-odds")


def test_circuits_views():
    run("views/circuits.py", lambda at: at.radio(key="ci_scope").set_value("All since 1950"))
    run("views/circuits.py", lambda at: at.selectbox(key="ci_year").set_value(1960), tab="car-vs-track-type")
    run("views/circuits.py", lambda at: at.selectbox(key="ci_one").set_value("monaco"), tab="circuit-profile")
    run("views/circuits.py", lambda at: at.selectbox(key="ci_one").set_value("pescara"), tab="circuit-profile")


def test_forecast_scorecard():
    def s(at):
        at.toggle(key="fs_oos").set_value(False)
        at.run()
        at.selectbox(key="fs_year").set_value(2015)
    run("views/ratings.py", s, tab="forecast-scorecard")


def test_lab_resample_covers_the_whole_lap():
    """The feed's samples start and end inside the lap: the resampled lap must run from 0 to the official time."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
    from lib import lab
    lap, v, t0 = 80.0, 216.0, 0.2                                    # 60 m/s for 80 s = 4,800 m
    d = np.arange(0, 4770, 10.0)
    g = pd.DataFrame({"distance_m": d, "time_s": t0 + d / 60, "lap_time_s": lap, "speed": v, "throttle": 100.0, "rpm": 11000.0,
                      "brake": False, "gear": 8, "drs": False, "x": d, "y": 0.0})
    r = lab.resample(g, 4800)
    assert r["t"][0] == 0 and r["t"][-1] == lap
    assert np.allclose(r["t"], np.linspace(0, lap, lab.N), atol=0.02)
    assert lab.resample(g[g.distance_m < 3000].assign(lap_time_s=50.2), 4800) is None      # a trace that lost part of the lap


def test_lab_sector_anchoring():
    """After anchoring, every driver reaches the shared sector lines exactly at his official times."""
    from lib import lab
    f = np.linspace(0, 1, lab.N)
    laps, sectors = {}, {}
    for i in range(6):
        total, shift = 80 + i * 0.1, (i - 3) * 0.04
        laps[str(i)] = (total, {"t": f * total + shift * np.sin(np.pi * f)})
        sectors[str(i)] = np.array([0.3, 0.4, 0.3]) * total
    lab.anchor_sectors(laps, sectors)
    hit = [np.interp(sectors[c][0], laps[c][1]["t"], f) for c in laps]
    assert np.ptp(hit) < 5e-4 and all((np.diff(laps[c][1]["t"]) >= 0).all() for c in laps)


def test_livery_pin_and_icons():
    """A pinned team paints the app, and every page has a drawable icon."""
    from lib import icons
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    at.radio(key="livery_team").set_value("Ferrari").run()
    assert not at.exception
    assert at.session_state["livery_pin"].startswith("#")
    assert all(len(icons.uris(n)) == 2 for n in icons.ICONS)


def test_circuit_outlines():
    from lib import lab
    o = lab.outline("monza")
    if o:                                                              # needs lap data, which CI builds without
        assert len(o["x"]) == len(o["y"]) > 50 and lab.outline_path(o).startswith("M")


def test_code_updated_under_a_running_app():
    """The host replaces files without a restart: pages must not run against modules from the previous version."""
    at = AppTest.from_file(APP, default_timeout=120)
    at.switch_page("views/season.py").run()
    assert not at.exception
    old = sys.modules["lib.ui"]
    del old.title                                   # the version in memory lacks what the new page needs
    sys.modules["lib"].code = "previous version"
    at.run()
    assert not at.exception, at.exception
    assert sys.modules["lib.ui"] is not old


def test_newer_data_arrives_in_the_background(tmp_path, monkeypatch):
    """A newer build replaces the open one without a restart, and answers cached from the old build are dropped."""
    import time
    import duckdb
    from lib import data as D

    def build(path, n):
        c = duckdb.connect(str(path))
        c.execute(f"create schema raw; create table raw.pipeline_meta as select {n} as built_at; create table t as select {n} as n")
        c.close()
    build(tmp_path / "f1.duckdb", 1)
    build(tmp_path / "remote.duckdb", 2)
    monkeypatch.setattr(D, "LOCAL", tmp_path / "f1.duckdb")
    monkeypatch.setattr(D, "DATA_URL", (tmp_path / "remote.duckdb").as_uri())
    monkeypatch.setattr(D, "_remote_tag", lambda: "v2")
    D._store.clear(); D._q.clear()
    try:
        monkeypatch.setenv("F1_OFFLINE", "1")
        assert D.q("select n from t").n[0] == 1
        monkeypatch.delenv("F1_OFFLINE")
        assert D.q("select n from t").n[0] == 1                       # the visitor who triggers the check does not wait
        for _ in range(100):
            if D._store().path != tmp_path / "f1.duckdb" and not D._store().busy.locked():
                break
            time.sleep(0.05)
        assert D.q("select n from t").n[0] == 2
        assert not list(tmp_path.glob("*.part"))
    finally:
        D._store.clear(); D._q.clear()


def _laps(n=6, lap=90.0, start=0.0, **over):
    d = pd.DataFrame({"lap_number": range(1, n + 1), "lap_start_s": [start + lap * i for i in range(n)], "lap_time_s": lap, "s1_s": 30.0, "s2_s": 35.0, "s3_s": lap - 65})
    for (row, col), v in over.pop("cells", {}).items():
        d.loc[row, col] = v
    return d


def test_race_line_times_repair_gaps_in_the_feed():
    from lib import race3d as X
    clean, laps = X.line_times(_laps(), 0)
    assert laps == 6 and len(clean) == 19 and clean[:4] == [0, 30, 65, 90] and clean[-1] == 540
    # a missing sector, a missing lap time and a nonsense sector must not move anything else
    broken, _ = X.line_times(_laps(cells={(1, "s1_s"): np.nan, (2, "lap_time_s"): np.nan, (3, "s2_s"): 900.0}), 0)
    assert np.allclose(broken, clean, atol=1.0) and (np.diff(broken) >= 0).all()
    # the last lap was never finished: the car stops at the last line it crossed
    short, laps = X.line_times(_laps(cells={(5, "lap_time_s"): np.nan, (5, "s2_s"): np.nan, (5, "s3_s"): np.nan}), 0)
    assert laps == 5 and short[-1] == 480


def test_race_stoppage_is_skipped_and_flags_come_from_messages():
    from lib import race3d as X
    cuts = X.stoppages([[0, 90, 100, 1900, 1950], [0, 95, 105, 1905]])
    clock = X.squeeze(cuts)
    assert cuts == [(105.0, 1795.0)] and clock(105) == 105 and clock(1900) == 111 and clock(1950) == 161
    m = pd.DataFrame({"t_s": [50.0, 80, 200, 260, 400, 900], "flag": [None] * 6,
                      "message": ["SAFETY CAR DEPLOYED", "SAFETY CAR IN THIS LAP", "VIRTUAL SAFETY CAR DEPLOYED", "VIRTUAL SAFETY CAR ENDING", "RED FLAG - RACE SUSPENDED", "RACE WILL RESUME AT 15:33"]})
    z = X.neutral(m, np.array([90.0, 180, 270]), 3000.0, [(420.0, 1500.0), (1950.0, 150.0)])
    assert [(x["k"], x["a"], x["b"]) for x in z] == [("sc", 50, 90), ("vsc", 200, 260), ("red", 400, 2100)]
    early = pd.DataFrame({"t_s": [-900.0, 100, 160, 300], "flag": ["RED", None, None, None],
                          "message": ["RED FLAG", "VSC DEPLOYED", "SAFETY CAR DEPLOYED", "SAFETY CAR IN THIS LAP"]})
    z = X.neutral(early, np.array([90.0, 180, 360]), 3000.0)          # stopped before the timing starts; a VSC that became a safety car
    assert [(x["k"], x["a"], x["b"]) for x in z] == [("vsc", 100, 160), ("sc", 160, 360)]
    p = X.penalties(pd.DataFrame({"t_s": [10.0, 20], "message": ["FIA STEWARDS: 5 SECOND TIME PENALTY FOR CAR 30 (LAW) - CAUSING A COLLISION",
                                                                "FIA STEWARDS: PENALTY SERVED - 5 SECOND TIME PENALTY FOR CAR 30 (LAW) - DRIVING ERRATICALLY"]}))
    assert [x["text"] for x in p] == ["LAW: 5 second time penalty, causing a collision"]


def test_race_replay_agrees_with_the_results():
    from lib import data as D, race3d as X
    rounds = D.q("select year, round from raw.ff1_laps where session = 'R' group by 1, 2 order by 1 desc, 2 desc limit 12")
    if rounds.empty:
        pytest.skip("no lap data in this warehouse")
    for y, r in rounds.itertuples(index=False):
        p = X.race(int(y), int(r))
        if p is None:
            continue
        assert all(b >= a for d in p["drivers"] for a, b in zip(d["t"], d["t"][1:])), (y, r)
        assert len({d["code"] for d in p["drivers"]}) == len(p["drivers"]) and p["drivers"][0]["pos"] == 1
        assert all(0 <= e["t"] <= p["end"] for e in p["events"])


def test_report_lead_changes_and_stints():
    from lib import report as R
    # A leads, stops on lap 3 and hands the lead to B, who then retires from it
    a = {"code": "A", "grid": 2, "t": [0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 330, 360, 391], "pits": [{"lap": 3}], "out": False}
    b = {"code": "B", "grid": 1, "t": [0, 31, 61, 91, 121, 151, 181, 211, 241, 271], "pits": [], "out": True}
    P = R.positions([a, b])
    assert P == [{"A": 2, "B": 1}, {"A": 1, "B": 2}, {"A": 1, "B": 2}, {"A": 1, "B": 2}, {"A": 1}]
    M, leader = R.lead_moments(P, {"A": a, "B": b}, [], lambda t: 1, {"A": "Alfa", "B": "Bravo"}, "A")
    assert leader == ["A"] * 4 and [m["text"] for m in M] == ["Alfa takes the lead from pole-sitter Bravo on the opening lap"]
    assert R.stints("MMMHHH", [1, 2, 3, 1, 2, 3], 6, [{"lap": 3}]) == [("M", 3), ("H", 3)]
    assert R.stints("IIIIII", [1, 2, 3, 1, 2, 3], 6, []) == [("I", 3), ("I", 3)]           # new tires of the same kind under a red flag


def test_every_recent_report_is_consistent():
    from lib import report as R
    s = R.races()
    if s.empty:
        pytest.skip("no lap data in this warehouse")
    for y, r in list(zip(s.year, s["round"]))[:30]:
        p = R.report(int(y), int(r))
        if p is None:
            continue
        assert p["head"].startswith(p["last"][p["winner"]["code"]]) and not re.search(r"\bnan\b|None", " ".join([p["head"], p["intro"], *(m["text"] for m in p["moments"])])), (y, r)
        assert len(p["moments"]) <= 9 and all(1 <= m["lap"] <= p["laps"] for m in p["moments"])
        assert all(m["gain"] == m["from"] - m["to"] for m in p["up"] + p["down"])
        assert all(sum(n for _, n in x["stints"]) <= p["laps"] for x in p["plan"])
