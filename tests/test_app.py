"""Smoke tests: every page renders without exceptions, including compare modes and older seasons."""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

os.environ.setdefault("F1_OFFLINE", "1")
APP = "../app/main.py"
PAGES = ["views/home.py", "views/season.py", "views/drivers.py", "views/teams.py", "views/race.py", "views/lab.py", "views/circuits.py", "views/ratings.py", "views/strategy.py", "views/about.py"]


def run(page, setup=None):
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    at.switch_page(page)
    at.run()
    if setup:
        setup(at)
        at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


@pytest.mark.parametrize("page", PAGES)
def test_pages_render(page):
    run(page)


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
    run("views/ratings.py", lambda at: at.selectbox(key="to_year").set_value(2021))


def test_circuits_views():
    run("views/circuits.py", lambda at: at.radio(key="ci_scope").set_value("All since 1950"))
    run("views/circuits.py", lambda at: at.selectbox(key="ci_year").set_value(1960))
    run("views/circuits.py", lambda at: at.selectbox(key="ci_one").set_value("monaco"))
    run("views/circuits.py", lambda at: at.selectbox(key="ci_one").set_value("pescara"))


def test_forecast_scorecard():
    def s(at):
        at.toggle(key="fs_oos").set_value(False)
        at.run()
        at.selectbox(key="fs_year").set_value(2015)
    run("views/ratings.py", s)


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
