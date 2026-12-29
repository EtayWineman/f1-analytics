"""The 3D front end: a small static web page (three.js) that receives one session's telemetry as arguments.
Source is in components/lab3d/src; the built files in components/lab3d/dist are committed, so running the app needs no Node."""
from pathlib import Path

import streamlit.components.v1 as components

DIST = Path(__file__).resolve().parents[1] / "components" / "lab3d" / "dist"
_component = components.declare_component("f1_lab3d", path=str(DIST))


def lab3d(data: dict, height: int = 780, key: str = "lab3d", mode: str = "lab", hero: dict | None = None):
    """mode="lab": the full 3D Lab. mode="hero": the car alone behind a headline; returns a number when the button is pressed."""
    return _component(data=data, height=height, mode=mode, hero=hero, key=key, default=None)
