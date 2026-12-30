"""Team (constructor) profiles and team comparison."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, links, ui

ui.page("Teams", "History, pace, reliability and pit crews", "teams")

career = D.q("select * from marts.constructor_career order by last_season desc, points desc")
years = D.seasons()
c1, c2, c3 = st.columns([1, 1.2, 2.6])
links.choice("team_mode", "view", ["Profile", "Compare"])
mode = c1.radio("View", ["Profile", "Compare"], horizontal=True, key="team_mode")
scopes = ["Current grid", "All teams"] + [str(y) for y in years[:40]]
want = set((links.asked("team") or links.asked("teams") or "").split(",")) & set(career.constructor_id)
if want and not links.asked("from") and "team_scope" not in st.session_state and not want <= set(career[career.last_season == years[0]].constructor_id):
    st.session_state["team_scope"] = "All teams"
links.choice("team_scope", "from", scopes, always=False)
scope = c2.selectbox("Teams from", scopes, key="team_scope")
if scope == "Current grid":
    pool = career[career.last_season == years[0]]
elif scope == "All teams":
    pool = career
else:
    pool = career[career.constructor_id.isin(D.q("select constructor_id from marts.constructor_season where year = ?", (int(scope),)).constructor_id)]
pool = pool.sort_values(["titles", "wins", "points"], ascending=False)
label = dict(zip(pool.constructor_id, pool.constructor_name + " (" + pool.first_season.astype(str) + "–" + pool.last_season.astype(str) + ")"))
ids = list(label)

if mode == "Profile":
    links.choice("team_one", "team", ids, "red-bull" if "red-bull" in ids else ids[0], name=str)
    tid = c3.selectbox("Team", ids, format_func=label.get, key="team_one")
    c = career.set_index("constructor_id").loc[tid]
    col = c.color
    ui.kpis([(f"{int(c.titles)}", "Constructors' titles", col), (f"{int(c.wins)}", "Wins", col), (f"{int(c.poles)}", "Poles", col),
             (f"{int(c.podiums)}", "Podiums", col), (f"{int(c.one_twos)}", "One-twos", col), (f"{int(c.races)}", "Races", col),
             (f"{c.first_season}–{c.last_season}", "Seasons", col)])
    cs = D.q("select * from marts.constructor_season where constructor_id = ? order by year", (tid,))
    ui.title(label[tid].split(" (")[0])
    t1, t2, t3, t4 = links.tabs(["History", "Season detail", "Reliability & pit crew", "Drivers"], "team_tab")
    if t1.open:
        with t1:
            fig = go.Figure()
            fig.add_trace(go.Bar(x=cs.year, y=cs.wins, name="Wins", marker_color=col,
                                 customdata=np.stack([cs.drivers, cs.engine.fillna("")], axis=1),
                                 hovertemplate="%{x}: %{y} wins<br>%{customdata[0]}<br>Engine: %{customdata[1]}<extra></extra>"))
            fig.add_trace(go.Scatter(x=cs.year, y=cs.championship_position, name="Championship position", yaxis="y2", mode="lines+markers",
                                     line=dict(color=ui.RB_YELLOW, width=2)))
            fig.update_layout(title="Wins and championship position by season", yaxis_title="Wins",
                              yaxis2=dict(title="Position", overlaying="y", side="right", autorange="reversed", showgrid=False, tickformat="d",
                                         dtick=1 if cs.championship_position.max() <= 10 else 2 if cs.championship_position.max() <= 20 else 5),
                              legend=dict(orientation="h", y=-0.18))
            ui.show(fig, 400, key="team_hist")
            fig = go.Figure(go.Scatter(x=cs.year, y=cs.median_quali_gap_pct, mode="lines+markers", line=dict(color=col, width=2.5),
                                       hovertemplate="%{x}: %{y:.2f}% off pole (median)<extra></extra>"))
            fig.update_layout(title="Typical qualifying gap to pole, best car (median per season)", yaxis=dict(title="% off pole", autorange="reversed"))
            ui.show(fig, 300, key="team_qgap")
    if t2.open:
        with t2:
            links.choice("team_season", "season", cs.year.tolist()[::-1], name=str, always=t2.open, parent=tid)
            y = st.selectbox("Season", cs.year.tolist()[::-1], key="team_season")
            qg = D.q("select q.round, r.race_slug, q.gap_to_pole_pct, q.best_position from marts.quali_gap_by_race q join staging.stg_races r using (race_key) "
                     "where q.constructor_id = ? and q.year = ? order by q.round", (tid, y))
            rs = D.q("select round, race_slug, driver_name, position, points, reason_retired, session from marts.fct_results "
                     "where constructor_id = ? and year = ? order by round", (tid, y))
            pts = rs.groupby(["round", "race_slug"], as_index=False).points.sum()
            fig = go.Figure()
            fig.add_trace(go.Bar(x=pts.race_slug, y=pts.points, name="Points (race + sprint)", marker_color=col))
            fig.add_trace(go.Scatter(x=qg.race_slug, y=qg.gap_to_pole_pct, name="Quali gap to pole %", yaxis="y2", mode="lines+markers",
                                     line=dict(color=ui.RB_YELLOW, width=2)))
            fig.update_layout(title=f"{y}: points per weekend and qualifying gap", yaxis_title="Points", hovermode="x unified",
                              yaxis2=dict(title="% off pole", overlaying="y", side="right", showgrid=False, rangemode="tozero"),
                              legend=dict(orientation="h", y=-0.2))
            ui.show(fig, 380, key="team_season_chart")
            grid = rs[rs.session == "R"].pivot_table(index="driver_name", columns="round", values="position", aggfunc="first")
            st.caption("Finishing positions (blank = did not finish)")
            st.dataframe(grid, width="stretch")
    if t3.open:
        with t3:
            rel = cs[cs.year >= 1980]
            fig = go.Figure(go.Bar(x=rel.year, y=rel.mechanical_dnf_pct, marker_color=col,
                                   customdata=np.stack([rel.mechanical_dnfs, rel.starts], axis=1),
                                   hovertemplate="%{x}: %{y:.1f}% (%{customdata[0]} of %{customdata[1]} starts)<extra></extra>"))
            fig.update_layout(title="Mechanical retirements, share of starts", yaxis_title="%")
            ui.show(fig, 300, key="team_rel")
            pc = D.q("select * from marts.pit_crew_season where constructor_id = ? order by year", (tid,))
            if not pc.empty:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=pc.year, y=pc.median_delta_s, name="Median", mode="lines+markers", line=dict(color=col, width=2.5)))
                fig.add_trace(go.Bar(x=pc.year, y=pc.slow_stops, name="Slow stops (3 s+ over median)", yaxis="y2", marker_color=ui.GRID))
                fig.add_hline(y=0, line=dict(color=ui.MUTED, dash="dot"))
                fig.update_layout(title="Pit-lane time vs each race's median (negative = faster)", yaxis_title="Seconds",
                                  yaxis2=dict(overlaying="y", side="right", showgrid=False, title="Slow stops"), legend=dict(orientation="h", y=-0.2))
                ui.show(fig, 320, key="team_pit")
    if t4.open:
        with t4:
            dr = D.q("""select ds.year, ds.driver_name, ds.championship_points, ds.wins, ds.championship_position
                        from marts.driver_season ds join (select distinct year, driver_id from marts.fct_results where constructor_id = ?) x using (year, driver_id)
                        order by year desc, championship_points desc""", (tid,))
            st.dataframe(dr.rename(columns={"year": "Season", "driver_name": "Driver", "championship_points": "Points (season)", "wins": "Wins",
                                            "championship_position": "Pos"}), hide_index=True, width="stretch")
            st.caption("Season totals include points scored for other teams in the same year.")

else:
    default = [t for t in ["red-bull", "mclaren", "mercedes", "ferrari"] if t in ids][:2] or ids[:2]
    links.many("team_many", "teams", ids, default, 4, name=str)
    sel = c3.multiselect("Teams (2–4)", ids, format_func=label.get, max_selections=4, key="team_many")
    if len(sel) < 2:
        st.info("Pick at least two teams.")
        st.stop()
    cc = career.set_index("constructor_id").loc[sel].reset_index()
    names = dict(zip(cc.constructor_id, cc.constructor_name))
    colors = dict(zip(cc.constructor_id, cc.color))
    if len(set(colors.values())) < len(colors):   # same livery color: fall back to the comparison palette
        colors = {t: ui.COMPARE[i] for i, t in enumerate(sel)}
    st.dataframe(cc.set_index("constructor_name")[["titles", "wins", "podiums", "poles", "one_twos", "races", "points", "first_season"]]
                 .rename(columns=lambda s: s.replace("_", " ").capitalize()).T, width="stretch")
    cs = D.q(f"select * from marts.constructor_season where constructor_id in ({','.join(['?'] * len(sel))}) order by year", tuple(sel))
    first = int(cs.groupby("constructor_id").year.min().max())
    lo, hi = int(cs.year.min()), int(cs.year.max())
    links.span("team_years", "years", lo, hi, (max(first, hi - 15), hi))
    yr = st.slider("Seasons", lo, hi, key="team_years")
    cs = cs[cs.year.between(*yr)]
    ui.title(" vs ".join(label[t].split(" (")[0] for t in sel))
    t1, t2, t3 = links.tabs(["Results", "Pace", "Reliability & pit crew"], "team_cmp_tab")
    if t1.open:
        with t1:
            metrics = ["championship_position", "championship_points", "wins", "podiums", "poles", "one_twos"]
            links.choice("team_cmp_metric", "metric", metrics, always=False)
            m = st.selectbox("Metric", metrics,
                             format_func=lambda s: s.replace("_", " ").capitalize(), key="team_cmp_metric")
            fig = go.Figure()
            for t in sel:
                s = cs[cs.constructor_id == t]
                fig.add_trace(go.Scatter(x=s.year, y=s[m], name=names[t], mode="lines+markers", line=dict(color=colors[t], width=2.5)))
            fig.update_layout(hovermode="x unified", yaxis_title=m.replace("_", " "), yaxis_autorange="reversed" if m == "championship_position" else True)
            ui.show(fig, 380, key="team_cmp_res")
    if t2.open:
        with t2:
            fig = go.Figure()
            for t in sel:
                s = cs[cs.constructor_id == t]
                fig.add_trace(go.Scatter(x=s.year, y=s.median_quali_gap_pct, name=names[t], mode="lines+markers", line=dict(color=colors[t], width=2.5)))
            fig.update_layout(title="Median qualifying gap to pole (lower is faster)", yaxis=dict(title="% off pole", autorange="reversed"), hovermode="x unified")
            ui.show(fig, 360, key="team_cmp_pace")
            last = int(cs.year.max())
            ys = sorted(int(v) for v in cs.year.unique())[::-1]
            links.choice("team_cmp_y", "season", ys, name=str, always=t2.open)
            y = st.selectbox("Race-by-race in", ys, key="team_cmp_y")
            qg = D.q(f"select * from marts.quali_gap_by_race where year = ? and constructor_id in ({','.join(['?'] * len(sel))}) order by round", (y, *sel))
            fig = go.Figure()
            for t in sel:
                s = qg[qg.constructor_id == t]
                fig.add_trace(go.Scatter(x=s["round"], y=s.gap_to_pole_pct.where(s.gap_to_pole_pct < 3), name=names[t], mode="lines+markers",
                                         line=dict(color=colors[t], width=2.5)))
            fig.update_layout(title=f"{y}: qualifying gap to pole by round", xaxis_title="Round", yaxis=dict(title="% off pole", autorange="reversed"), hovermode="x unified")
            ui.show(fig, 320, key="team_cmp_rounds")
    if t3.open:
        with t3:
            fig = go.Figure()
            for t in sel:
                s = cs[cs.constructor_id == t]
                fig.add_trace(go.Bar(x=s.year, y=s.mechanical_dnf_pct, name=names[t], marker_color=colors[t]))
            fig.update_layout(title="Mechanical retirements, share of starts", barmode="group", yaxis_title="%")
            ui.show(fig, 320, key="team_cmp_rel")
            pc = D.q(f"select * from marts.pit_crew_season where constructor_id in ({','.join(['?'] * len(sel))}) and year between ? and ? order by year", (*sel, *yr))
            fig = go.Figure()
            for t in sel:
                s = pc[pc.constructor_id == t]
                fig.add_trace(go.Scatter(x=s.year, y=s.median_delta_s, name=names[t], mode="lines+markers", line=dict(color=colors[t], width=2.5)))
            fig.add_hline(y=0, line=dict(color=ui.MUTED, dash="dot"))
            fig.update_layout(title="Pit-lane time vs race median (negative = faster)", yaxis_title="Seconds", hovermode="x unified")
            ui.show(fig, 320, key="team_cmp_pit")
