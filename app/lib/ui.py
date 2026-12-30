"""Look and feel: F1 dark theme for Plotly, page header, figure strip, icons, motion, livery color."""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from lib import icons

BG, PANEL, GRID, TEXT, MUTED = "#15151E", "#1F1F27", "#2A2A34", "#F4F4F6", "#A9A9B4"
F1_RED, RB_YELLOW = "#E10600", "#FFC906"
TYRE = {"SOFT": "#FF3333", "MEDIUM": "#FFD12E", "HARD": "#F0F0F0", "INTERMEDIATE": "#39B54A", "WET": "#00AEEF"}
COMPARE = ["#3671C6", "#FF8000", "#27F4D2", "#E80020", "#FFC906", "#B6BABD"]   # for overlays of 2-6 items
FONT = "Titillium Web, sans-serif"

pio.templates["f1"] = go.layout.Template(layout=go.Layout(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family=FONT, color=TEXT, size=13), title=dict(font=dict(size=25, family="Saira Extra Condensed, Titillium Web, sans-serif", weight=600), x=0, xanchor="left"),
    xaxis=dict(automargin=True, gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(color=MUTED)),
    yaxis=dict(automargin=True, gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(color=MUTED)),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=MUTED)),
    hoverlabel=dict(bgcolor="#262631", bordercolor="#3C3C47", font=dict(family=FONT, color=TEXT)),
    margin=dict(l=10, r=10, t=48, b=10), colorway=COMPARE,
))
pio.templates.default = "f1"

CSS = """
<style>
@property --livery { syntax: "<color>"; inherits: true; initial-value: #E10600; }
@property --n { syntax: "<integer>"; inherits: false; initial-value: 0; }
:root { --panel: #1F1F27; --line: #30303B; --chalk: #F4F4F6; --mut: #A9A9B4; --disp: "Saira Extra Condensed", "Titillium Web", sans-serif; transition: --livery .7s ease; }
.stMainBlockContainer { position: relative; padding: 2rem 3rem 4rem; max-width: 1560px; }
[data-testid="stElementContainer"]:has([data-testid="stMarkdownContainer"] > style) { display: none; }
[data-testid="stHeader"] { background: transparent; height: 2.2rem; }
.stMain h2, .stMain h3 { font-family: var(--disp); font-weight: 800; letter-spacing: 0; line-height: 1; }
.stMain h2 { font-size: 2.5rem; } .stMain h3 { font-size: 2rem; } .stMain h4 { font-family: var(--disp); font-size: 1.6rem; font-weight: 600; }
.stMain p, .stMain li { max-width: 78ch; } .stMain [data-testid="stCaptionContainer"] p { max-width: none; }

/* page header: the icon sits on a leaning livery panel */
.hd { display: flex; align-items: stretch; gap: 1.5rem; margin: 0 0 .4rem; min-height: 104px; }
.hd .slab { flex: 0 0 132px; background: var(--livery); clip-path: polygon(24px 0, 100% 0, calc(100% - 24px) 100%, 0 100%); display: grid; place-items: center; color: var(--ink, #fff); }
.hd .slab svg { width: 62px; height: 62px; } .hd .slab .ac { fill: var(--ink, #fff); } .hd .slab .ac [stroke] { stroke: var(--ink, #fff); }
.hd h1 { font: 800 clamp(3rem, 5.4vw, 5.2rem)/.86 var(--disp); margin: 0; padding: .4rem 0 .5rem; letter-spacing: -.005em; }
.hd p { color: var(--mut); margin: 0; font-size: 1.05rem; }

.st-key-share { position: absolute !important; z-index: 5; top: 3.3rem; right: 3rem; width: 150px !important; }

/* key figures: one strip, like a timing screen, not a row of cards */
.fig { display: flex; flex-wrap: wrap; border-top: 3px solid var(--livery); border-bottom: 1px solid var(--line); margin: .5rem 0 1rem; }
.fig > div { flex: 1 1 auto; padding: .85rem 1.1rem .8rem; border-left: 1px solid var(--line); min-width: 0; }
.fig > div:first-child { flex-grow: 1.3; border-left: 0; padding-left: 0; }
.fig .v { font: 800 2.7rem/.92 var(--disp); font-variant-numeric: tabular-nums; white-space: nowrap; }
.fig > div:first-child .v { font-size: 3.5rem; } .fig .v i { display: inline-block; width: .16em; height: .72em; background: var(--c); margin-right: .16em; transform: skewX(-12deg); }
.fig .l { font-weight: 600; margin-top: .3rem; line-height: 1.25; } .fig .d { color: var(--mut); font-size: .9rem; line-height: 1.3; }
.roll { --n: var(--to); counter-reset: n var(--n); transition: --n 1s cubic-bezier(.2, .8, .2, 1); } .roll::after { content: counter(n); }
@starting-style { .roll { --n: 0; } }

/* tabs and switches */
[data-testid="stTabs"] [role="tablist"] { gap: 1.6rem; border-bottom: 1px solid var(--line); }
[data-testid="stTabs"] [role="tab"] { padding: .35rem 0 .5rem; }
[data-testid="stTabs"] [role="tab"] p { font: 600 1.45rem/1 var(--disp); color: var(--mut); transition: color .2s; }
[data-testid="stTabs"] [role="tab"]:hover p, [data-testid="stTabs"] [role="tab"][aria-selected="true"] p { color: var(--chalk); }
[data-testid="stTabs"] [role="tablist"] > div:not([role]), [data-baseweb="tab-highlight"], .react-aria-SelectionIndicator { background-color: var(--livery) !important; height: 4px !important; }
[role="tabpanel"] { animation: wipe .5s cubic-bezier(.3, .8, .2, 1); }
[data-testid="stRadio"] [role="radiogroup"] { gap: 0; background: var(--panel); border: 1px solid var(--line); border-radius: .5rem; padding: 3px; width: fit-content; }
[data-testid="stRadio"] [role="radiogroup"] label { margin: 0; padding: .3rem .85rem; border-radius: .35rem; transition: background .2s; }
[data-testid="stRadio"] [role="radiogroup"] label :is(div, span):not(:has(p, input)):not(p *) { display: none; }
[data-testid="stRadio"] label:has(input:checked) { background: var(--chalk); } [data-testid="stRadio"] label:has(input:checked) p { color: #15151E; font-weight: 600; }
[data-testid="stRadio"] label:has(input:focus-visible) { outline: 2px solid #7FB2FF; outline-offset: 1px; }

button[data-variant="segmented_control"][aria-checked="true"] { background: var(--chalk) !important; border-color: var(--chalk) !important; } button[data-variant="segmented_control"][aria-checked="true"] p { color: #15151E !important; font-weight: 600; }

/* motion: panels wipe in, charts draw from left to right */
@keyframes wipe { from { clip-path: inset(0 100% 0 0); } to { clip-path: inset(0 0 0 0); } }
.js-plotly-plot .cartesianlayer { animation: wipe 1.1s cubic-bezier(.25, .7, .2, 1); }

/* landing page */
.tower > div { position: relative; display: grid; grid-template-columns: 2.2rem 1fr auto; align-items: center; height: 2.7rem; margin-bottom: 3px; padding: 0 .9rem 0 0; isolation: isolate; }
.tower > div::before { content: ""; position: absolute; z-index: -1; inset: 0 auto 0 2.2rem; width: calc((100% - 2.2rem) * var(--w) / 100%); width: calc(var(--w) * .93); background: linear-gradient(90deg, color-mix(in srgb, var(--c) 78%, #15151E), color-mix(in srgb, var(--c) 34%, #15151E)); clip-path: polygon(0 0, 100% 0, calc(100% - 10px) 100%, 0 100%); animation: wipe .9s cubic-bezier(.2, .8, .2, 1); }
.tower b { font: 800 1.5rem/1 var(--disp); color: var(--mut); } .tower span { font-weight: 600; padding-left: .8rem; text-shadow: 0 1px 3px #15151E; } .tower em { font: 800 1.6rem/1 var(--disp); font-style: normal; font-variant-numeric: tabular-nums; }
.next { display: grid; grid-template-columns: 1.25fr 1fr; gap: 1.6rem; align-items: center; } .next svg { width: 100%; }
.next path { fill: none; stroke-linejoin: round; stroke-linecap: round; } .next .bed { stroke: #33333F; stroke-width: 9; } .next .ln { stroke: var(--livery); stroke-width: 3; stroke-dasharray: 1; animation: draw 2.2s ease-out; }
.next .car { stroke: var(--chalk); stroke-width: 6; stroke-dasharray: .004 .996; animation: lap 9s linear infinite; }
.next ol { list-style: none; margin: .5rem 0 0; padding: 0; } .next li { display: flex; align-items: center; gap: .6rem; margin: 0 !important; padding: .28rem 0; border-top: 1px solid var(--line); font-weight: 600; } .next li b { font: 800 1.3rem/1 var(--disp); width: 1.1rem; box-shadow: -.55rem 0 0 -.0rem transparent; border-left: 4px solid var(--c); padding-left: .45rem; box-sizing: content-box; } .next li em { margin-left: auto; font-style: normal; font-weight: 400; color: var(--mut); font-variant-numeric: tabular-nums; }
.laps { display: grid; grid-template-columns: repeat(auto-fill, minmax(132px, 1fr)); gap: 1.4rem 1rem; margin: .4rem 0 1.4rem; }
.laps svg { width: 100%; overflow: visible; } .laps path { fill: none; stroke: var(--c); stroke-width: 2.4; stroke-linejoin: round; stroke-dasharray: 1; animation: draw 1.5s ease-in-out calc(var(--i) * 55ms) backwards; }
.laps div:hover path { animation: again 1.3s ease-in-out; stroke-width: 3.4; } .laps b { font: 800 1.5rem/1 var(--disp); margin-right: .45rem; } .laps span { color: var(--mut); font-size: .88rem; }
@keyframes draw { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } } @keyframes again { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } } @keyframes lap { from { stroke-dashoffset: 1; } to { stroke-dashoffset: 0; } }

/* race report */
.story { font-size: 1.15rem; line-height: 1.55; margin: .2rem 0 1.2rem !important; }
.lead { display: flex; gap: 2px; margin: .5rem 0 0; } .lead div { flex: var(--n) 1 0; min-width: 0; background: var(--c); color: var(--i); font: 800 1.25rem/2.3rem var(--disp); height: 2.3rem; padding-left: .5rem; overflow: hidden; white-space: nowrap; }
.leadz { position: relative; height: 7px; margin-top: 3px; background: #26262F; } .leadz i { position: absolute; top: 0; bottom: 0; left: var(--a); width: var(--w); background: #FFC400; } .leadz i.red { background: #FF2D20; }
.leadx { display: flex; justify-content: space-between; color: var(--mut); font-size: .85rem; margin: .25rem 0 1.4rem; }
.rows { display: grid; gap: 1px; margin: .3rem 0 1.2rem; } .rows > div { display: grid; grid-template-columns: var(--g, 4px minmax(0, 1fr) auto auto); align-items: center; gap: .8rem; padding: .42rem 0; border-top: 1px solid var(--line); }
.rows i { width: 4px; height: 1.25rem; background: var(--c); transform: skewX(-12deg); } .rows b { font: 800 1.45rem/1 var(--disp); font-variant-numeric: tabular-nums; } .rows span { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .rows em { font-style: normal; color: var(--mut); font-variant-numeric: tabular-nums; white-space: nowrap; } .rows .up { color: #3DDC84; } .rows .dn { color: #FF6B5E; }
.plan { display: flex; gap: 2px; height: 1.5rem; } .plan u { flex: var(--n) 1 0; min-width: 0; background: var(--t); color: #15151E; text-decoration: none; font-weight: 700; font-size: .85rem; line-height: 1.5rem; padding-left: .45rem; overflow: hidden; white-space: nowrap; } .plan s { flex: var(--n) 1 0; }
.key { display: flex; flex-wrap: wrap; gap: .3rem 1.2rem; color: var(--mut); font-size: .9rem; } .key i { display: inline-block; width: .8rem; height: .8rem; background: var(--t); margin-right: .4rem; vertical-align: -.08rem; }
.pace { height: .55rem; background: linear-gradient(90deg, var(--c) var(--w), #26262F var(--w)); }
.st-key-moments [data-testid="stPageLink"] a { padding: .5rem .2rem; border-top: 1px solid var(--line); border-radius: 0; } .st-key-moments [data-testid="stPageLink"] p { max-width: none; font-size: 1.05rem; white-space: normal; } .st-key-moments { gap: 0 !important; }

.flow { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); margin: .4rem 0 1.2rem; } .flow div { background: var(--panel); padding: 1rem 1.6rem 1.1rem 2rem; clip-path: polygon(0 0, calc(100% - 16px) 0, 100% 50%, calc(100% - 16px) 100%, 0 100%, 16px 50%); margin-right: -8px; color: var(--mut); font-size: .92rem; line-height: 1.35; } .flow b { display: block; font: 800 1.6rem/1.1 var(--disp); color: var(--chalk); } .flow div:last-child { background: var(--livery); color: var(--ink); } .flow div:last-child b { color: inherit; }

/* navigation rail */
section[data-testid="stSidebar"] { width: 116px !important; min-width: 116px !important; max-width: 116px !important; background: #101017; border-right: 1px solid var(--line); }
section[data-testid="stSidebar"][data-collapsed="true"] { min-width: 0 !important; }
[data-testid="stSidebarContent"] { scrollbar-width: none; } [data-testid="stSidebarHeader"] { height: 64px; padding: 0 0 0 .6rem; justify-content: center; position: relative; }
[data-testid="stSidebarHeader"]::before { content: ""; width: 54px; height: 34px; background: linear-gradient(var(--livery), var(--livery)) 0 0/18px 17px no-repeat, linear-gradient(var(--chalk), var(--chalk)) 18px 17px/18px 17px no-repeat, linear-gradient(var(--livery), var(--livery)) 36px 0/18px 17px no-repeat, linear-gradient(#3A3A47, #3A3A47) 0 17px/18px 17px no-repeat, linear-gradient(#3A3A47, #3A3A47) 18px 0/18px 17px no-repeat, linear-gradient(#3A3A47, #3A3A47) 36px 17px/18px 17px no-repeat; transform: skewX(-14deg); }
[data-testid="stLogoSpacer"] { display: none; } [data-testid="stSidebarCollapseButton"] { position: absolute; right: 0; opacity: 0; } [data-testid="stSidebarHeader"]:hover [data-testid="stSidebarCollapseButton"], [data-testid="stSidebarCollapseButton"]:focus-within { opacity: 1; }
[data-testid="stSidebarNavItems"] { padding: 0; max-height: none !important; } [data-testid="stSidebarNavItems"] li { margin: 0; }
[data-testid="stSidebarNavLinkContainer"], [data-testid="stSidebarNavLink"] { margin: 0 !important; width: 100%; }
[data-testid="stSidebarNavLink"] { position: relative; display: block !important; height: 63px !important; min-height: 0 !important; padding: 40px 2px 0 !important; border-radius: 0 !important; text-align: center; color: var(--mut); background: none !important; }
[data-testid="stSidebarNavLink"] > span:first-child { display: none; } [data-testid="stSidebarNavLink"] > span { display: block; height: auto; line-height: 1; margin: 0; padding: 0; } [data-testid="stSidebarNavLink"] [data-testid="stMarkdownContainer"] { overflow: visible; }
[data-testid="stSidebarNavLink"] p { font-size: .82rem !important; line-height: 1.35; text-align: center; color: inherit; font-weight: 600; }
[data-testid="stSidebarNavLink"]::before, [data-testid="stSidebarNavLink"]::after { content: ""; position: absolute; left: calc(50% - 14px); top: 9px; width: 28px; height: 28px; background: currentColor; -webkit-mask: var(--il) center/contain no-repeat; mask: var(--il) center/contain no-repeat; }
[data-testid="stSidebarNavLink"]::after { background: var(--livery); -webkit-mask-image: var(--ia); mask-image: var(--ia); transition: transform .45s cubic-bezier(.3, 1.4, .5, 1); }
[data-testid="stSidebarNavLink"]:hover { color: var(--chalk); } [data-testid="stSidebarNavLink"]:hover::after { transform: var(--mv); }
[data-testid="stSidebarUserContent"] { padding: .8rem .5rem 1rem; } [data-testid="stSidebar"] [data-testid="stPopover"] button { width: 100%; padding: .3rem .2rem; font-size: .82rem; }
@media (max-width: 768px) { .st-key-share { top: .55rem; right: 1rem; } .stMainBlockContainer { position: relative; } .stMainBlockContainer { padding: 3.2rem 1rem 3rem; } .hd { gap: .9rem; min-height: 80px; } .hd .slab { flex-basis: 84px; } .hd .slab svg { width: 40px; height: 40px; } .fig > div { flex-basis: 40%; } .fig > div:first-child { flex-basis: 100%; } .next { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } .roll { --n: var(--to) !important; } }
</style>
"""


def _ink(color: str) -> str:
    """Black or white, whichever reads better on this color."""
    r, g, b = (int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in (r, g, b)]
    return "#101017" if .2126 * lin[0] + .7152 * lin[1] + .0722 * lin[2] > .22 else "#FFFFFF"


def shell(pages: list[tuple[str, str]], current: str) -> str:
    """Per-page CSS: the rail's icons, the active item, and the livery sweep. The sweep's animation is named after
    the page, so the browser replays it whenever the page changes and never on an ordinary rerun."""
    css = []
    for i, (name, _) in enumerate(pages, 1):
        il, ia = icons.uris(name)
        css.append(f'[data-testid="stSidebarNavItems"] li:nth-of-type({i}) {{ --il: {il}; --ia: {ia}; --mv: {icons.ICONS[name][2]}; }}')
    n = [p[1] for p in pages].index(current) + 1 if current in [p[1] for p in pages] else 1
    k = f"p{n}"
    css.append(f'''[data-testid="stSidebarNavItems"] li:nth-of-type({n}) a {{ color: var(--chalk) !important; box-shadow: inset 4px 0 var(--livery); background: linear-gradient(90deg, rgba(255,255,255,.07), transparent) !important; }}
@keyframes sweep-{k} {{ from {{ transform: translateX(-135%) skewX(-14deg); }} to {{ transform: translateX(135%) skewX(-14deg); }} }}
@keyframes open-{k} {{ from {{ clip-path: polygon(0 0, 0 0, -14% 100%, 0 100%); }} to {{ clip-path: polygon(0 0, 114% 0, 100% 100%, 0 100%); }} }}
.stApp::after {{ content: ""; position: fixed; inset: 0 -8vw; z-index: 999990; pointer-events: none; transform: translateX(-135%);
  background: linear-gradient(90deg, transparent 0 8%, var(--livery) 8% 12%, transparent 12% 15%, var(--livery) 15% 62%, var(--chalk) 62% 65%, #101017 65% 88%, transparent 88% 91%, var(--livery) 91% 93%, transparent 93%);
  animation: sweep-{k} .5s cubic-bezier(.45, .1, .3, 1); }}
.stMainBlockContainer {{ animation: open-{k} .3s cubic-bezier(.3, .3, .2, 1) .05s backwards; }}''')
    return "<style>" + "\n".join(css) + "</style>"


def livery(color: str | None, slot=None):
    """Repaint the app in a color (unless the visitor has pinned a team). The change fades, because --livery is animatable."""
    color = st.session_state.get("livery_pin") or color or F1_RED
    if not str(color).startswith("#") or len(str(color)) != 7:
        color = F1_RED
    (slot or st).markdown(f"<style>:root {{ --livery: {color}; --ink: {_ink(color)}; }}</style>", unsafe_allow_html=True)


_share = components.declare_component("f1_share", path=str(Path(__file__).resolve().parents[1] / "components" / "share"))


# Streamlit loads its chart and table code only when a page first needs it. The names contain a build hash, so look them up.
_HEAVY = sorted("static/js/" + f.name for k in ("PlotlyChart.", "DataFrame.", "arrowFormatUtils.")
                for f in (Path(st.__file__).parent / "static" / "static" / "js").glob(k + "*.js")) + ["component/f1_lab3d/lab.js"]


def share(query: str, button: bool = True):
    """The Copy link button: the current address with the complete view, whatever the address bar shows.
    It also fetches the heavy front-end files ahead of time, so the next page has its charts ready."""
    with st.container(key="share"):
        _share(query=query, button=button, warm=_HEAVY, key="share_link", default=None)


def title(text: str):
    """The browser tab's title, which is also what a bookmark or a shared link is called."""
    st.set_page_config(page_title=f"{text}, F1 Analytics")


def page(title: str, sub: str, icon: str):
    st.markdown(f'<div class="hd"><div class="slab">{icons.inline(icon)}</div><div><h1>{title}</h1><p>{sub}</p></div></div>', unsafe_allow_html=True)


def kpis(items: list[tuple[str, str, str | None]], paint: bool = True):
    """items: (value, label, accent color). The first item leads the strip and, with paint, sets the page's livery."""
    if paint:
        livery(items[0][2])
    cells = []
    for v, l, col in items:
        head, *rest = str(l).split(" · ")
        val = (f'<span class="roll" style="--to:{v}" role="text" aria-label="{v}"></span>' if str(v).isdigit() and len(str(v)) < 5 and int(v) < 1900 else str(v))
        cells.append(f'<div style="--c:{col or "#5A5A68"}"><div class="v">{"<i></i>" if col else ""}{val}</div><div class="l">{head}</div>'
                     + (f'<div class="d">{", ".join(rest)}</div>' if rest else "") + "</div>")
    st.markdown(f'<div class="fig">{"".join(cells)}</div>', unsafe_allow_html=True)


def freshness(meta: dict):
    lap = f", with lap data for {meta['lap_races']} races" if meta["lap_races"] else ""
    st.caption(f"Results through the **{meta['last_race']}** ({meta['last_race_date']:%b %d, %Y}){lap}. Refreshed {meta['built_at']:%b %d, %Y at %H:%M} UTC.")


def fmt_lap(s: float | None) -> str:
    if s is None or s != s:
        return "–"
    m, sec = divmod(s, 60)
    return f"{int(m)}:{sec:06.3f}" if m else f"{sec:.3f}"


def show(fig: go.Figure, height: int = 420, key: str | None = None):
    fig.update_layout(height=height)
    st.plotly_chart(fig, width="stretch", theme=None, config={"displaylogo": False}, key=key)


def no_laps_note():
    st.info("There is no lap-by-lap data for this selection. It starts in 2023 and arrives a few hours after each session.")
