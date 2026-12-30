"""3D Lab: the car, one lap between two drivers, the whole grid, and the full race, replayed in 3D from real timing data."""
import streamlit as st

from lib import lab, links, race3d, ui
from lib.lab3d import lab3d

ui.page("3D Lab", "Real telemetry, replayed in 3D", "lab")
s = lab.sessions()
if s.empty:
    st.info("No telemetry in the warehouse yet. It arrives with the next scheduled refresh (2023 onward).")
    st.stop()

c1, c2, c3 = st.columns([1, 3, 1.4])
years = [int(y) for y in sorted(s.year.unique(), reverse=True)]
links.choice("lab_year", "year", years, name=str)
year = c1.selectbox("Season", years, key="lab_year")
sy = s[s.year == year]
rounds = sy.drop_duplicates("round").set_index("round")
links.choice("lab_round", "round", rounds.index.tolist(), name=str, parent=year)
rnd = c2.selectbox("Race weekend", rounds.index.tolist(), key="lab_round",
                   format_func=lambda r: f"R{r} · {rounds.loc[r, 'circuit']}, {rounds.loc[r, 'country']}")
have = sy[sy["round"] == rnd].set_index("session")
names = {"Q": "Qualifying", "R": "Race"}
kinds = [k for k in names if k in have.index]
links.choice("lab_session", "session", kinds)
ses = c3.segmented_control("Session", kinds, format_func=names.get, key="lab_session", required=True)
ui.title(f"{rounds.loc[rnd, 'circuit']} {year} in 3D")

data = lab.payload(int(year), int(rnd), ses)
if data is None:
    st.warning("The timing feed for this session has too many gaps to replay. Pick the other session or another weekend.")
    st.stop()
ui.livery(data["drivers"][0]["color"])
# the 3D page keeps its own state; mirror it in the address, and send it a state when a link (or Back) brings one
VIEW = ["show", "a", "b", "part", "system", "skin", "camera", "color", "follow", "t"]
fresh = links.outside(VIEW)
if fresh is not None or "lab_in" not in st.session_state:
    st.session_state["lab_in"] = {"n": st.session_state.get("lab_in", {}).get("n", 0) + 1, **(fresh or {})}
now = lab3d({**data, "race": race3d.race(int(year), int(rnd))}, state=st.session_state["lab_in"])
shown = fresh if fresh is not None or not isinstance(now, dict) or now.get("n") != st.session_state["lab_in"]["n"] else now
if isinstance(now, dict) and st.session_state.get("lab_seen") != now.get("n"):
    st.session_state["lab_seen"] = now.get("n")      # the first report of a restored view: nothing was clicked yet
    links.settle()
for p in VIEW:
    links.put(p, (shown or st.session_state["lab_in"]).get(p))
st.page_link("views/race.py", label="Results, lap chart and strategy for this race", query_params={"year": str(year), "round": str(rnd)})
missing = int(have.loc[ses, "drivers"]) - len(data["drivers"])
st.caption("Each driver's fastest lap of the session, from the official timing feed (about four samples a second). Lap and sector times are exact; "
           "gaps between the sector lines are estimates. The two cars share the circuit's center line, because the feed is not precise enough to show "
           "racing lines, and the circuit is drawn flat because elevation is not in the data."
           + " In the race view, cars are exact at the two sector lines and the finish of every lap, and move at a typical pace in between; where they "
           "sit across the track is only for readability. Passes are worked out from the running order, so contact, team orders and mistakes count too."
           + (f" {missing} {'driver is' if missing == 1 else 'drivers are'} left out because the feed lost part of the lap." if missing > 0 else ""))
with st.expander("How to use it"):
    st.markdown("""* **The car:** drag to turn it, scroll to zoom, and click a part for what it does, its key figures and this lap's data. **Show** groups 18 parts by system. Switch the wings between
  corner and straight mode, look through the skin, or pull the car apart.
* **The lap:** two drivers start together. Color the circuit by speed, pedals, gear or who is faster, ride along with the chase, onboard or helicopter
  camera, or let the guided walk-through show where the time is won.
* **The whole grid:** every driver's best lap at once, with live gaps. Click a name to follow that car.
* **The race:** the whole Grand Prix with every car. Follow a driver from the order on the left, jump to the next pass, stop or flag, and speed it up
  to 60×. The chart below shows everyone's position; yellow and red bands are safety cars and red flags.
* **Timeline:** drag along the speed trace to jump anywhere on the lap; the arrow keys move it by half a second.""")
