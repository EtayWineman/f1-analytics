"""F1 Analytics: entry point. Run with `streamlit run app/main.py`."""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
from lib import ui  # noqa: E402

st.set_page_config(page_title="F1 Analytics", page_icon="🏎️", layout="wide", initial_sidebar_state="expanded")
st.markdown(ui.CSS, unsafe_allow_html=True)

nav = st.navigation({
    "Overview": [st.Page("views/season.py", title="Season", icon="🏆", default=True, url_path="season")],
    "Explore": [
        st.Page("views/lab.py", title="3D Lab", icon="🧊", url_path="lab"),
        st.Page("views/drivers.py", title="Drivers", icon="👤", url_path="drivers"),
        st.Page("views/teams.py", title="Teams", icon="🏎️", url_path="teams"),
        st.Page("views/race.py", title="Race explorer", icon="🏁", url_path="race"),
        st.Page("views/circuits.py", title="Circuits", icon="🗺️", url_path="circuits"),
    ],
    "Analysis": [
        st.Page("views/ratings.py", title="Ratings & predictions", icon="📈", url_path="ratings"),
        st.Page("views/strategy.py", title="Strategy & car performance", icon="🔧", url_path="strategy"),
    ],
    "Project": [st.Page("views/about.py", title="About & data", icon="ℹ️", url_path="about")],
})
with st.sidebar:
    st.markdown("### 🏎️ F1 Analytics")
    st.caption("Every season since 1950, refreshed after each race.")
nav.run()
