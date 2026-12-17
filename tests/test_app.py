"""Smoke tests: every page renders without exceptions, including compare modes and older seasons."""
import os
import pytest
from streamlit.testing.v1 import AppTest

os.environ.setdefault("F1_OFFLINE", "1")
APP = "../app/main.py"
PAGES = ["views/season.py", "views/drivers.py", "views/teams.py", "views/race.py", "views/circuits.py", "views/ratings.py", "views/strategy.py", "views/about.py"]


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
