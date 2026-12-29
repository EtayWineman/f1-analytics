"""3D Lab: the car, one lap between two drivers, and the whole grid, replayed in 3D from real telemetry."""
import streamlit as st

from lib import lab, ui
from lib.lab3d import lab3d

ui.page("3D Lab", "Real telemetry, replayed in 3D", "lab")
s = lab.sessions()
if s.empty:
    st.info("No telemetry in the warehouse yet. It arrives with the next scheduled refresh (2023 onward).")
    st.stop()

c1, c2, c3 = st.columns([1, 3, 1.4])
year = c1.selectbox("Season", sorted(s.year.unique().tolist(), reverse=True), key="lab_year")
sy = s[s.year == year]
rounds = sy.drop_duplicates("round").set_index("round")
rnd = c2.selectbox("Race weekend", rounds.index.tolist(), key="lab_round",
                   format_func=lambda r: f"R{r} · {rounds.loc[r, 'circuit']}, {rounds.loc[r, 'country']}")
have = sy[sy["round"] == rnd].set_index("session")
names = {"Q": "Qualifying", "R": "Race"}
ses = c3.segmented_control("Session", [k for k in names if k in have.index], format_func=names.get, key="lab_session",
                           default="Q" if "Q" in have.index else "R", required=True)

data = lab.payload(int(year), int(rnd), ses)
if data is None:
    st.warning("The timing feed for this session has too many gaps to replay. Pick the other session or another weekend.")
    st.stop()
ui.livery(data["drivers"][0]["color"])
lab3d(data)
missing = int(have.loc[ses, "drivers"]) - len(data["drivers"])
st.caption("Each driver's fastest lap of the session, from the official timing feed (about four samples a second). Lap and sector times are exact; "
           "gaps between the sector lines are estimates. The two cars share the circuit's center line, because the feed is not precise enough to show "
           "racing lines, and the circuit is drawn flat because elevation is not in the data."
           + (f" {missing} {'driver is' if missing == 1 else 'drivers are'} left out because the feed lost part of the lap." if missing > 0 else ""))
with st.expander("How to use it"):
    st.markdown("""* **The car:** drag to turn it, scroll to zoom, and click a part for what it does, its key figures and this lap's data. **Show** groups 18 parts by system. Switch the wings between
  corner and straight mode, look through the skin, or pull the car apart.
* **The lap:** two drivers start together. Color the circuit by speed, pedals, gear or who is faster, ride along with the chase, onboard or helicopter
  camera, or let the guided walk-through show where the time is won.
* **The whole grid:** every driver's best lap at once, with live gaps. Click a name to follow that car.
* **Timeline:** drag along the speed trace to jump anywhere on the lap; the arrow keys move it by half a second.""")
