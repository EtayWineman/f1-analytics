"""Look and feel: F1 dark theme for Plotly, page header, KPI cards, colour helpers."""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

BG, PANEL, GRID, TEXT, MUTED = "#15151E", "#1F1F27", "#2A2A34", "#F4F4F6", "#A2A2AB"
F1_RED, RB_YELLOW = "#E10600", "#FFC906"
TYRE = {"SOFT": "#FF3333", "MEDIUM": "#FFD12E", "HARD": "#F0F0F0", "INTERMEDIATE": "#39B54A", "WET": "#00AEEF"}
COMPARE = ["#3671C6", "#FF8000", "#27F4D2", "#E80020", "#FFC906", "#B6BABD"]   # for overlays of 2-6 items
FONT = "Titillium Web, sans-serif"

pio.templates["f1"] = go.layout.Template(layout=go.Layout(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family=FONT, color=TEXT, size=13), title=dict(font=dict(size=16)),
    xaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(color=MUTED)),
    yaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(color=MUTED)),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=MUTED)),
    hoverlabel=dict(bgcolor="#262631", bordercolor="#3C3C47", font=dict(family=FONT, color=TEXT)),
    margin=dict(l=10, r=10, t=40, b=10), colorway=COMPARE,
))
pio.templates.default = "f1"

CSS = f"""
<style>
.block-container {{ padding-top: 1.6rem; max-width: 1400px; }}
h1, h2, h3 {{ letter-spacing: -.01em; }}
.f1-kicker {{ color: {MUTED}; font-size: .78rem; letter-spacing: .14em; text-transform: uppercase; font-weight: 600; margin-bottom: .2rem; }}
.f1-title {{ border-left: 5px solid {F1_RED}; padding-left: .8rem; margin-bottom: .6rem; }}
.f1-title h1 {{ margin: 0; padding: 0; font-weight: 700; }}
.kpi {{ background: {PANEL}; border: 1px solid {GRID}; border-radius: .7rem; padding: .8rem 1rem; position: relative; overflow: hidden; height: 100%; }}
.kpi::before {{ content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--c, {F1_RED}); }}
.kpi .v {{ font-size: clamp(1.15rem, 1.55vw, 1.8rem); font-weight: 700; line-height: 1.12; font-variant-numeric: tabular-nums; word-break: keep-all !important; overflow-wrap: normal !important; hyphens: none; }}
.kpi .l {{ color: {MUTED}; font-size: .8rem; margin-top: .2rem; }}
.chip {{ display: inline-block; padding: .1rem .55rem; border-radius: 999px; font-size: .78rem; font-weight: 600; border: 1px solid {GRID}; color: {MUTED}; margin-right: .3rem; }}
.note {{ color: {MUTED}; font-size: .82rem; }}
[data-testid="stMetricValue"] {{ font-variant-numeric: tabular-nums; }}
</style>
"""


def page(title: str, kicker: str, icon: str = "🏁"):
    st.markdown(f'<div class="f1-kicker">{kicker}</div><div class="f1-title"><h1>{title}</h1></div>', unsafe_allow_html=True)


def kpis(items: list[tuple[str, str, str | None]]):
    """items: (value, label, accent colour)"""
    cols = st.columns(len(items))
    for c, (v, l, col) in zip(cols, items):
        c.markdown(f'<div class="kpi" style="--c:{col or F1_RED}"><div class="v">{v}</div><div class="l">{l}</div></div>', unsafe_allow_html=True)


def freshness(meta: dict):
    lap = f" · lap data for {meta['lap_races']} races" if meta["lap_races"] else " · lap data loading"
    st.caption(f"Data through **{meta['last_race']}** ({meta['last_race_date']:%d %b %Y}) · refreshed {meta['built_at']:%d %b %Y %H:%M} UTC · F1DB {meta['commit']}{lap}")


def fmt_lap(s: float | None) -> str:
    if s is None or s != s:
        return "–"
    m, sec = divmod(s, 60)
    return f"{int(m)}:{sec:06.3f}" if m else f"{sec:.3f}"


def show(fig: go.Figure, height: int = 420, key: str | None = None):
    fig.update_layout(height=height)
    st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False}, key=key)


def no_laps_note():
    st.info("Lap-by-lap data (FastF1) covers 2018 onwards and is still loading for this selection. "
            "The scheduled refresh backfills it a few seasons per run.", icon="⏱️")
