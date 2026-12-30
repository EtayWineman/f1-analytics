"""Landing page: the car in the leader's (or the visitor's team's) color, the next race, and the season as circuits."""
from datetime import date

import streamlit as st

from lib import data as D, lab, report, ui
from lib.lab3d import lab3d

year = D.seasons()[0]
ds = D.q("select * from marts.driver_season where year = ? order by championship_position nulls last, championship_points desc", (year,))
planned = D.q("select count(*) n from staging.stg_races where year = ?", (year,)).n.iloc[0]
run = D.q("select count(distinct race_key) n from marts.fct_results where year = ? and session = 'R'", (year,)).n.iloc[0]
nxt = D.q("""select r.*, c.name as circuit, c.country from staging.stg_races r left join staging.stg_circuits c using (circuit_id)
             where r.race_date >= ? and not exists (select 1 from marts.fct_results f where f.race_key = r.race_key) order by r.race_date limit 1""",
          (date.today(),))

# the star of the page: the championship leader, or the best driver of the team the visitor picked
pin = st.session_state.get("livery_pin")
star = ds[ds.team_color == pin].iloc[0] if pin and (ds.team_color == pin).any() else ds.iloc[0]
ui.livery(star.team_color)
pos = int(star.championship_position) if star.championship_position == star.championship_position else None
if pos == 1:
    line = f"{year} world champion" if run >= planned else f"Leads the {year} championship"
else:
    line = f"P{pos} in the {year} championship" if pos else f"{year} season"
codes = D.q("select driver_id, any_value(driver_code) code from marts.fct_results where year = ? group by 1", (year,)).set_index("driver_id").code

s = lab.sessions()
hero = lab.payload(int(s.year.iloc[0]), int(s["round"].iloc[0]), "Q") if not s.empty else None
if hero:
    me = [d for d in hero["drivers"] if d["code"] == codes.get(star.driver_id)]
    rest = [d for d in hero["drivers"] if d["code"] != codes.get(star.driver_id)]
    small = {**hero, "id": hero["id"] + "-hero-" + (me or rest)[0]["code"], "drivers": ((me or []) + rest)[:2]}
    go = lab3d(small, height=640, key="hero", mode="hero",
               hero={"name": star.driver_name.split(" ", 1)[-1], "line": f"{line}, {star.championship_points:g} points and {int(star.wins)} win{'s' if star.wins != 1 else ''}",
                     "next": None if nxt.empty else {"name": f"{nxt.circuit.iloc[0]}, {nxt.country.iloc[0]}", "date": f"{nxt.race_date.iloc[0]:%Y-%m-%d}"}})
    if go and go != st.session_state.get("hero_seen"):
        st.session_state["hero_seen"] = go
        st.switch_page("views/lab.py")

c1, c2 = st.columns([1, 1], gap="large")
with c1:
    st.markdown("## Championship")
    top = ds.head(8)
    lead = top.championship_points.max()
    st.markdown('<div class="tower">' + "".join(
        f'<div style="--c:{r.team_color};--w:{r.championship_points / lead * 100:.1f}%"><b>{i}</b><span>{r.driver_name}</span><em>{r.championship_points:g}</em></div>'
        for i, r in enumerate(top.itertuples(), 1)) + "</div>", unsafe_allow_html=True)
with c2:
    fc = D.q("select * from marts.next_race_forecast order by pred_position limit 5")
    if nxt.empty:
        st.markdown("## Next race")
        st.write("The next calendar is not published yet.")
    else:
        r = nxt.iloc[0]
        st.markdown(f"## Next: {r.circuit}")
        o = lab.outline_svg(r.circuit_id, 320, 170, 14)
        art = f'<svg viewBox="0 0 320 170" role="img" aria-label="Outline of {r.circuit}"><path class="bed" pathLength="1" d="{o}"/><path class="ln" pathLength="1" d="{o}"/><path class="car" pathLength="1" d="{o}"/></svg>' if o else ""
        rows = "".join(f'<li style="--c:{f.color}"><b>{int(f.pred_position)}</b>{f.driver_name}<em>{"" if i == 0 else f"+{f.pred_gap_pct - fc.pred_gap_pct.iloc[0]:.2f}%"}</em></li>' for i, f in enumerate(fc.itertuples()))
        st.markdown(f'<div class="next">{art}<div><p>Round {int(r["round"])}, {r.race_date:%B} {r.race_date.day}, {r.race_date.year}. Our qualifying forecast:</p><ol>{rows}</ol></div></div>', unsafe_allow_html=True)

newest = report.races().head(1)
rep = report.report(int(newest.year[0]), int(newest["round"][0])) if len(newest) else None
if rep:
    st.markdown("## Latest race report")
    st.markdown(f"**{newest.circuit[0]} {rep['year']}: {rep['head']}.** {rep['intro']}")
    st.page_link("views/report.py", label="Read the full report", query_params={"year": str(rep["year"]), "round": str(rep["round"])})

st.markdown(f"## {year}, race by race")
st.markdown("Every circuit drawn from the cars' own position data, in the winning team's color.")
w = D.q("""select f.round, f.driver_code, f.driver_name, f.constructor_name, f.constructor_color, r.circuit_id, c.name circuit
           from marts.fct_results f join staging.stg_races r using (race_key) left join staging.stg_circuits c on c.circuit_id = r.circuit_id
           where f.year = ? and f.session = 'R' and f.is_win order by f.round""", (year,))
cells = []
for i, r in enumerate(w.itertuples()):
    o = lab.outline_svg(r.circuit_id)
    art = f'<path pathLength="1" d="{o}"/>' if o else ""
    cells.append(f'<div style="--c:{r.constructor_color};--i:{i}" title="{r.driver_name}, {r.constructor_name}"><svg viewBox="0 0 100 70" aria-hidden="true">{art}</svg><b>{r.driver_code}</b><span>{r.circuit}</span></div>')
st.markdown(f'<div class="laps">{"".join(cells)}</div>', unsafe_allow_html=True)
ui.freshness(D.meta())
