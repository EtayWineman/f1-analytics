"""Race report: what decided a Grand Prix. Written automatically from the data as soon as a race has results and lap times."""
from itertools import groupby

import streamlit as st

from lib import links, report, ui

ui.page("Race report", "What decided each Grand Prix, written from the data", "report")
s = report.races()
if s.empty:
    ui.no_laps_note()
    st.stop()
c1, c2 = st.columns([1, 3])
years = [int(y) for y in s.year.unique()]
links.choice("rep_year", "year", years, name=str)
year = c1.selectbox("Season", years, key="rep_year")
sy = s[s.year == year].set_index("round")
links.choice("rep_round", "round", sy.index.tolist(), name=str, parent=year)
rnd = c2.selectbox("Grand Prix", sy.index.tolist(), format_func=lambda r: f"R{r} · {sy.official_name[r]}", key="rep_round")
r = report.report(int(year), int(rnd))
ui.title(f"{sy.circuit[rnd]} {year} report")
if r is None:
    st.info("The timing feed lost most of this race, so there is no report. The results are in Races.")
    st.stop()

MUT, last, color, total = ui.MUTED, r["last"], r["color"], r["laps"]
html = lambda h, where=st: where.markdown(h, unsafe_allow_html=True)  # noqa: E731
pct = lambda p: "over 99%" if 0.995 <= p < 1 else "under 1%" if 0 < p < 0.005 else f"{p:.0%}"  # noqa: E731
stay = lambda n, w: f"{n} {w}" + ("" if n == 1 else "s")  # noqa: E731
figures = [(r["winner"]["name"], f"Winner · {r['winner']['team']}", r["winner"]["color"])]
if r["margin"] is not None:
    figures.append((f"{r['margin']:.3f} s", "Winning margin", None))
ui.kpis(figures + [(str(r["changes"]), "Lead changes", None), (str(r["passes"]), "Passes on track", None), (str(r["stops"]), "Pit stops", None), (str(r["outs"]), "Retirements", None)])

html(f"## {r['head']}")
html(f'<p class="story">{r["intro"]}</p>')
cells = []
for code, g in groupby(r["leaders"]):
    n = len(list(g))
    c = color.get(code, MUT)
    cells.append(f'<div style="--n:{n};--c:{c};--i:{ui._ink(c)}" title="{last.get(code, "")}, {stay(n, "lap")}">{code if n > total * 0.09 else ""}</div>')
bands = "".join(f'<i class="{z["k"]}" style="--a:{(z["a"] - 1) / total * 100:.1f}%;--w:{(z["b"] - z["a"] + 1) / total * 100:.1f}%" title="{dict(sc="Safety car", vsc="Virtual safety car", red="Red flag")[z["k"]]}"></i>' for z in r["zones"])
html(f'<div class="lead">{"".join(cells)}</div><div class="leadz">{bands}</div><div class="leadx"><span>Lap 1</span><span>Who led each lap{"; safety cars in yellow, red flags in red" if r["zones"] else ""}</span><span>Lap {total}</span></div>')

c1, c2 = st.columns([1.35, 1], gap="large")
with c1:
    st.markdown("### How it unfolded")
    st.caption("Click a moment to watch it in the 3D replay.")
    with st.container(key="moments"):
        if not r["moments"]:
            st.write("A quiet race: no lead changes, safety cars or late moves among the front-runners.")
        for m in r["moments"]:
            go = {"year": str(year), "round": str(rnd), "show": "race"}
            if m["who"]:
                go |= {"a": m["who"], "camera": "heli"}
            if m["t"] > 1:
                go["t"] = f"{m['t']:.1f}"
            st.page_link("views/lab.py", label=f"**Lap {m['lap']}**  {m['text']}", query_params=go, width="stretch")
with c2:
    st.markdown("### Championship after this race")
    out = []
    for t in r["table"]:
        move = "" if t["was"] is None or t["was"] == t["pos"] else f'<b class="up">▲{t["was"] - t["pos"]}</b>' if t["was"] > t["pos"] else f'<b class="dn">▼{t["pos"] - t["was"]}</b>'
        o = t["odds"] if t["odds"] is not None and t["odds"] >= 0.005 else None
        chance = "" if o is None else f"{pct(o)} title chance" + (f", was {pct(t['odds0'])}" if t["odds0"] is not None and abs(t["odds0"] - o) >= 0.01 else "")
        out.append(f'<div style="--g:2rem 4px minmax(0,1fr) auto auto auto;--c:{t["color"]}"><b>{t["pos"]}</b><i></i><span>{t["name"]}</span><em>{chance if r["left"] else ""}</em>{move or "<b></b>"}<b>{t["points"]:g}</b></div>')
    html(f'<div class="rows">{"".join(out)}</div>')
    st.caption(f"{stay(r['left'], 'race')} left after this one. Title chances come from the simulation in Predictions." if r["left"] else "The final standings.")

c1, c2 = st.columns(2, gap="large")
for col, name, rows, cls in ((c1, "Biggest climbers", r["up"], "up"), (c2, "Biggest losses", r["down"], "dn")):
    with col:
        st.markdown(f"### {name}")
        html('<div class="rows">' + ("".join(f'<div style="--c:{m["color"]}"><i></i><span>{m["name"]}</span><em>P{m["from"]} to P{m["to"]}</em><b class="{cls}">{"+" if m["gain"] > 0 else "−"}{abs(m["gain"])}</b></div>' for m in rows)
                                     or "<div><span>Nobody among the finishers.</span></div>") + "</div>")
st.caption("Places between the starting grid and the final result, for classified drivers. Some places come from retirements and penalties, not only from passes.")

st.markdown("### The strategies")
W = r["plan"][0]
used = [report.TYRE.get(c, "Unknown") for c, _ in W["stints"]]
same = sum([c for c, _ in p["stints"]] == [c for c, _ in W["stints"]] for p in r["plan"][:10]) - 1
lines = [f"{last[W['code']]} ran " + ", then ".join(("a new set of " if i and used[i - 1] == t else "") + f"{t.lower()}s for {stay(n, 'lap')}" for i, (t, (_, n)) in enumerate(zip(used, W["stints"]))) + "."
         + (f" {stay(same, 'other driver')} in the top ten used the same sequence of tires." if same > 0 else " Nobody else in the top ten used the same sequence of tires.")]
for g in r["gains"]:
    how = "by stopping first" if g["first"] else "by staying out longer"
    lines.append(f"{last[g['a']]} got ahead of {last[g['b']]} {how}, with stops {stay(g['laps'], 'lap')} apart.")
if r["quick"]:
    lines.append(f"The quickest timed stop was {last[r['quick'][1]]}'s: {r['quick'][0]:.1f} seconds on lap {r['quick'][2]}.")
st.markdown("\n".join(f"* {x}" for x in lines))
rows = "".join(f'<div style="--g:2rem 3.2rem minmax(0,1fr)"><b>{p["pos"]}</b><span>{p["code"]}</span><div class="plan">'
               + "".join(f'<u style="--n:{n};--t:{ui.TYRE.get({"S": "SOFT", "M": "MEDIUM", "H": "HARD", "I": "INTERMEDIATE", "W": "WET"}.get(c), MUT)}" title="{report.TYRE.get(c, "Unknown")}, {stay(n, "lap")}">{n if n > total * 0.04 else ""}</u>' for c, n in p["stints"])
               + (f'<s style="--n:{total - sum(n for _, n in p["stints"])}"></s>' if total > sum(n for _, n in p["stints"]) else "") + "</div></div>" for p in r["plan"][:10])
seen = [c for c in "SMHIW" if any(c == x for p in r["plan"][:10] for x, _ in p["stints"])]
key = "".join(f'<span><i style="--t:{ui.TYRE[{"S": "SOFT", "M": "MEDIUM", "H": "HARD", "I": "INTERMEDIATE", "W": "WET"}[c]]}"></i>{report.TYRE[c]}</span>' for c in seen)
html(f'<div class="key">{key}<span>Numbers are laps on each set</span></div><div class="rows">{rows}</div>')

c1, c2 = st.columns(2, gap="large")
with c1:
    st.markdown("### Race pace")
    if r["pace"]:
        top = max(p["gap"] for p in r["pace"]) or 1
        html('<div class="rows">' + "".join(f'<div style="--g:4px 3.2rem minmax(0,1fr) auto;--c:{color.get(p["code"], MUT)}"><i></i><span>{p["code"]}</span><div class="pace" style="--w:{max(p["gap"] / top * 100, 1):.0f}%"></div><em>{"Fastest" if i == 0 else f"+{p["gap"]:.2f} s"}</em></div>' for i, p in enumerate(r["pace"])) + "</div>")
        st.caption("Gap per lap to the fastest driver: the median of clean laps, without traffic correction. Tires and pit timing affect it.")
    else:
        st.write("Too few clean laps to compare.")
if f := r["forecast"]:
    with c2:
        st.markdown("### Our qualifying forecast, checked")
        better = "better than" if f["rho"] > f["avg"] + 0.03 else "worse than" if f["rho"] < f["avg"] - 0.03 else "about the same as"
        miss = max(f["rows"], key=lambda x: abs(x["pred"] - x["real"]))
        text = f"Based only on the races before this one. It {'called pole correctly' if f['pole'] else 'missed the pole-sitter'} and was {f['mae']:.1f} places off per driver on average, {better} usual (accuracy {f['rho']:.2f}, typical {f['avg']:.2f}, perfect is 1)."
        if abs(miss["pred"] - miss["real"]) >= 4:
            text += f" The biggest surprise was {miss['name']}: forecast P{miss['pred']}, qualified P{miss['real']}."
        st.markdown(text)
        out = "".join(f'<div style="--g:2rem 4px minmax(0,1fr) auto;--c:{x["color"]}"><b>{x["real"]}</b><i></i><span>{x["name"]}</span><em>{"Exactly right" if x["pred"] == x["real"] else f"Forecast P{x["pred"]}"}</em></div>' for x in f["rows"][:10])
        html(f'<div class="rows">{out}</div>')

c1, c2 = st.columns(2)
c1.page_link("views/lab.py", label="Replay the whole race in 3D", query_params={"year": str(year), "round": str(rnd), "show": "race"})
c2.page_link("views/race.py", label="Full results, telemetry and lap charts", query_params={"year": str(year), "round": str(rnd)})
st.caption("This report writes itself from timing data and results. Passes are worked out from the running order at the timing lines, so a mistake or a place handed back counts as one, "
           "and it does not know about things the data cannot show, such as team orders or radio messages.")
