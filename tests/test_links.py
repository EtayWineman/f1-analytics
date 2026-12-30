"""Shareable links: an address restores the view, a change updates it, landing never rewrites it, bad values are ignored."""
import os

import pytest
from streamlit.testing.v1 import AppTest

os.environ.setdefault("F1_OFFLINE", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = """
import streamlit as st
from lib import links
links.begin("p")
links.choice("y", "year", [2026, 2025, 2024], name=str)
st.selectbox("Year", [2026, 2025, 2024], key="y")
links.choice("r", "round", [3, 2, 1], name=str, parent=st.session_state["y"])
st.selectbox("Round", [3, 2, 1], key="r")
links.many("d", "drivers", ["max-verstappen", "lando-norris", "ayrton-senna"], ["max-verstappen"], 2, name=str)
st.multiselect("Drivers", ["max-verstappen", "lando-norris", "ayrton-senna"], key="d")
links.flag("s", "smooth", True)
st.toggle("Smooth", key="s")
links.span("yrs", "years", 1950, 2026, (2000, 2026))
st.slider("Years", 1950, 2026, key="yrs")
t = links.tabs(["Results", "Lap chart & gaps"], "tab")
st.text(links.flush())
"""


def start(**params):
    import sys
    sys.path.insert(0, os.path.join(HERE, "..", "app"))
    at = AppTest.from_string(SCRIPT)
    for k, v in params.items():
        at.query_params[k] = v
    at.run()
    assert not at.exception, at.exception
    return at


def bar(at):
    return {k: v[0] if isinstance(v, list) else v for k, v in dict(at.query_params).items()}


def test_address_restores_the_view():
    at = start(year="2024", round="1", drivers="ayrton-senna,lando-norris", smooth="no", years="1980-1990", tab="lap-chart-gaps")
    s = at.session_state
    assert (s["y"], s["r"], s["d"], s["s"], tuple(s["yrs"]), s["tab"]) == \
        (2024, 1, ["ayrton-senna", "lando-norris"], False, (1980, 1990), "Lap chart & gaps")


def test_landing_does_not_rewrite_but_copy_is_complete():
    at = start()
    assert bar(at) == {}
    assert at.text[0].value == "year=2026&round=3&drivers=max-verstappen&years=2000-2026"


def test_a_change_updates_the_address_and_resets_what_depends_on_it():
    at = start(year="2026", round="1")
    at.selectbox(key="y").set_value(2025).run()
    assert at.session_state["r"] == 3                        # a new season starts at its latest race
    assert bar(at)["year"] == "2025" and bar(at)["round"] == "3"
    at.query_params["year"] = "2024"                         # Back, or an edit by hand
    at.run()
    assert at.session_state["y"] == 2024


@pytest.mark.parametrize("bad", [dict(year="1890"), dict(round="x"), dict(drivers="nobody,,"), dict(smooth="maybe"), dict(years="2030-10"),
                                 dict(years="2020-1990"), dict(tab="<script>"), dict(drivers="a" * 5000)])
def test_bad_values_fall_back(bad):
    at = start(**bad)
    s = at.session_state
    assert s["y"] == 2026 and s["r"] == 3 and s["d"] == ["max-verstappen"] and tuple(s["yrs"]) == (2000, 2026) and s["tab"] == "Results"


@pytest.mark.parametrize("page,params,key,want", [
    ("drivers", dict(view="compare", drivers="ayrton-senna,alain-prost"), "drv_many", ["ayrton-senna", "alain-prost"]),
    ("teams", dict(team="brabham"), "team_one", "brabham"),
    ("race", dict(year="1988", round="16"), "race_round", 16),
    ("season", dict(year="1950"), "season_year", 1950),
    # sparse records that once crashed: a driver and a team that never placed in a championship, an early race
    ("drivers", dict(driver="tony-rolt"), "drv_one", "tony-rolt"),
    ("drivers", dict(driver="rudolf-krause"), "drv_one", "rudolf-krause"),
    ("teams", dict(team="eurobrun"), "team_one", "eurobrun"),
    ("race", dict(year="1957", round="2"), "race_round", 2)])
def test_real_pages_open_from_a_link(page, params, key, want):
    at = AppTest.from_file("../app/main.py", default_timeout=180)
    at.switch_page(f"views/{page}.py")
    for k, v in params.items():
        at.query_params[k] = v
    at.run()
    assert not at.exception, at.exception
    assert at.session_state[key] == want
