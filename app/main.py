"""F1 Analytics: entry point. Run with `streamlit run app/main.py`."""
import sys
from pathlib import Path

import streamlit as st

HERE = Path(__file__).parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
# Streamlit Community Cloud updates the files under a running app. Pages are read fresh on every run, but imported
# modules stay in memory, so a new page could meet an old module. Reload ours whenever their files have changed.
code = tuple(sorted((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in (HERE / "lib").glob("*.py")))
if "lib" in sys.modules and getattr(sys.modules["lib"], "code", None) != code:
    for name in [m for m in list(sys.modules) if m == "lib" or m.startswith("lib.")]:
        sys.modules.pop(name, None)
import lib  # noqa: E402
from lib import data as D, links, ui  # noqa: E402
lib.code = code

st.set_page_config(page_title="F1 Analytics", page_icon=str(Path(__file__).parent / "static" / "favicon.svg"), layout="wide", initial_sidebar_state="auto")

# file, title, address, icon. The Material icon is only a fallback for browsers that cannot draw our own set.
PAGES = [("home", "Home", "", "home", "home"), ("season", "Season", "season", "season", "trophy"), ("report", "Report", "report", "report", "article"),
         ("lab", "3D Lab", "lab", "lab", "view_in_ar"),
         ("drivers", "Drivers", "drivers", "drivers", "person"), ("teams", "Teams", "teams", "teams", "groups"), ("race", "Races", "race", "race", "flag"),
         ("circuits", "Circuits", "circuits", "circuits", "route"), ("ratings", "Predictions", "ratings", "ratings", "speed"),
         ("strategy", "Strategy", "strategy", "strategy", "tire_repair"), ("about", "About", "about", "about", "info")]
nav = st.navigation([st.Page(f"views/{f}.py", title=t, icon=f":material/{m}:", url_path=u or None, default=not u) for f, t, u, _, m in PAGES])

st.markdown(ui.CSS, unsafe_allow_html=True)
st.markdown(ui.shell([(i, u) for _, _, u, i, _ in PAGES], nav.url_path), unsafe_allow_html=True)
teams = D.current_teams()
with st.sidebar, st.popover("Livery", width="stretch"):
    pick = st.radio("Paint the app", ["Follow the page"] + teams.constructor_name.tolist(), key="livery_team",
                    captions=["Uses the driver, team or winner on screen"] + [""] * len(teams))
st.session_state["livery_pin"] = None if pick == "Follow the page" else teams.set_index("constructor_name").color[pick]
ui.livery(teams.color.iloc[0])          # the championship leader's color until a page sets its own
links.begin(nav.url_path)
try:
    nav.run()
except BaseException as e:
    if type(e).__name__ == "StopException":        # st.stop() ends a page early but normally; other exits are reruns or errors
        ui.share(links.flush())
    raise
query = links.flush()
ui.share(query, button=bool(nav.url_path))         # the landing page has nothing to select
