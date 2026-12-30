"""Driver profiles and driver comparison."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, links, ui

ui.page("Drivers", "Careers, teammate battles and side-by-side comparisons", "drivers")

career = D.q("select * from marts.driver_career order by last_season desc, points desc")
years = D.seasons()
c1, c2, c3 = st.columns([1, 1.2, 2.6])
links.choice("drv_mode", "view", ["Profile", "Compare"])
mode = c1.radio("View", ["Profile", "Compare"], horizontal=True, key="drv_mode")
scopes = ["Current grid", "All drivers"] + [str(y) for y in years[:40]]
want = set((links.asked("driver") or links.asked("drivers") or "").split(",")) & set(career.driver_id)
if want and not links.asked("from") and "drv_scope" not in st.session_state and not want <= set(career[career.last_season == years[0]].driver_id):
    st.session_state["drv_scope"] = "All drivers"          # a link to a past driver must find him
links.choice("drv_scope", "from", scopes, always=False)
scope = c2.selectbox("Drivers from", scopes, key="drv_scope")
if scope == "Current grid":
    pool = career[career.last_season == years[0]]
elif scope == "All drivers":
    pool = career
else:
    pool = career[career.driver_id.isin(D.q("select driver_id from marts.driver_season where year = ?", (int(scope),)).driver_id)]
pool = pool.sort_values(["wins", "points"], ascending=False)
label = dict(zip(pool.driver_id, pool.driver_name + " (" + pool.first_season.astype(str) + "–" + pool.last_season.astype(str) + ")"))
ids = list(label)

if mode == "Profile":
    links.choice("drv_one", "driver", ids, "max-verstappen" if "max-verstappen" in ids else ids[0], name=str)
    did = c3.selectbox("Driver", ids, format_func=label.get, key="drv_one")
    c = career.set_index("driver_id").loc[did]
    col = c.team_color or ui.F1_RED
    ui.kpis([
        (f"{int(c.titles)}", "World titles", col), (f"{int(c.wins)}", f"Wins · {c.win_pct:g}% of starts", col),
        (f"{int(c.poles)}", "Poles", col), (f"{int(c.podiums)}", "Podiums", col), (f"{int(c.starts)}", "Starts", col),
        (f"{c.points:,.0f}", "Championship points", col),
        (f"{int(c.quali_h2h_won)}–{int(c.quali_h2h_n - c.quali_h2h_won)}" if c.quali_h2h_n == c.quali_h2h_n else "–", "Qualifying vs teammates", col),
    ])
    st.caption(f"{c.nationality} · {c.first_season}–{c.last_season} · last team: {c.last_team}")
    ds = D.q("select * from marts.driver_season where driver_id = ? order by year", (did,))
    rh = D.q("select * from marts.driver_rating_history where driver_id = ? order by race_key", (did,))

    ui.title(c["name"] if "name" in c else label[did].split(" (")[0])
    t1, t2, t3, t4 = links.tabs(["Career", "Teammates", "Season detail", "Rating"], "drv_tab")
    if t1.open:
        with t1:
            fig = go.Figure()
            fig.add_trace(go.Bar(x=ds.year, y=ds.championship_points, marker_color=ds.team_color.fillna(ui.MUTED), name="Points",
                                 customdata=np.stack([ds.teams, ds.championship_position.fillna(0), ds.wins], axis=1),
                                 hovertemplate="%{x} · %{customdata[0]}<br>%{y:g} pts · P%{customdata[1]} · %{customdata[2]} wins<extra></extra>"))
            fig.add_trace(go.Scatter(x=ds.year, y=ds.championship_position, name="Championship position", yaxis="y2", mode="lines+markers",
                                     line=dict(color=ui.RB_YELLOW, width=2), marker=dict(size=7)))
            fig.update_layout(title="Points and championship position by season", barmode="overlay",
                              yaxis=dict(title="Points"), yaxis2=dict(title="Position", overlaying="y", side="right", autorange="reversed", showgrid=False, tickformat="d",
                                          dtick=1 if ds.championship_position.max() <= 10 else 2 if ds.championship_position.max() <= 20 else 5),
                              legend=dict(orientation="h", y=-0.18))
            ui.show(fig, 400, key="car_pts")
            show_cols = {"year": "Season", "teams": "Team", "starts": "Starts", "wins": "Wins", "podiums": "Podiums", "poles": "Poles",
                         "championship_points": "Points", "championship_position": "Pos", "avg_grid": "Avg grid", "avg_finish": "Avg finish",
                         "dnfs": "DNFs", "mechanical_dnfs": "Mech. DNFs"}
            st.dataframe(ds[list(show_cols)].rename(columns=show_cols).sort_values("Season", ascending=False).round(1),
                         hide_index=True, width="stretch")
    if t2.open:
        with t2:
            h = D.q("""select h.teammate_id, d.name as teammate, min(h.year) as first, max(h.year) as last, count(*) as races,
                              count(*) filter (where quali_ahead) as q_won, count(quali_ahead) as q_n,
                              count(*) filter (where race_ahead) as r_won, count(race_ahead) as r_n,
                              median(quali_gap_raw) filter (where abs(quali_gap_raw) < 3) as gap, sum(points) as pts, sum(tm_points) as tm_pts
                       from marts.teammate_h2h h left join staging.stg_drivers d on d.driver_id = h.teammate_id
                       where h.driver_id = ? group by 1, 2 order by first""", (did,))
            if h.empty:
                st.info("No teammate comparisons for this driver.")
            else:
                h["label"] = h.teammate + " (" + h["first"].astype(str) + ")"
                fig = go.Figure(go.Bar(y=h.label, x=-h.gap, orientation="h",
                                       marker_color=np.where(h.gap < 0, "#3671C6", ui.F1_RED),
                                       customdata=np.stack([h.q_won, h.q_n - h.q_won, h.r_won, h.r_n - h.r_won, h.races], axis=1),
                                       hovertemplate="%{y}<br>Quali %{customdata[0]}–%{customdata[1]} · Race %{customdata[2]}–%{customdata[3]}<br>%{x:+.2f}% median gap<extra></extra>"))
                fig.update_layout(title="Median qualifying advantage over each teammate (positive = faster)", xaxis_title="% of lap time",
                                  yaxis=dict(autorange="reversed"))
                ui.show(fig, max(260, 34 * len(h) + 80), key="tm_bar")
                tbl = h.assign(Quali=h.q_won.astype(str) + "–" + (h.q_n - h.q_won).astype(str), Race=h.r_won.astype(str) + "–" + (h.r_n - h.r_won).astype(str),
                               Years=h["first"].astype(str) + "–" + h["last"].astype(str), Gap=h.gap.round(3))
                st.dataframe(tbl[["teammate", "Years", "races", "Quali", "Race", "Gap", "pts", "tm_pts"]]
                             .rename(columns={"teammate": "Teammate", "races": "Races", "pts": "Points", "tm_pts": "Teammate points", "Gap": "Quali gap %"}),
                             hide_index=True, width="stretch")
    if t3.open:
        with t3:
            ys = ds.year.tolist()[::-1]
            links.choice("drv_season", "season", ys, name=str, always=t3.open, parent=did)
            y = st.selectbox("Season", ys, key="drv_season")
            r = D.q("""select round, race_slug, session, grid, position, position_text, points, constructor_name, reason_retired, quali_position
                       from marts.fct_results where driver_id = ? and year = ? order by round, session desc""", (did, y))
            rr = r[r.session == "R"]
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=rr.race_slug, y=rr.grid.where(rr.grid > 0), name="Grid", mode="markers", marker=dict(symbol="line-ew-open", size=14, color=ui.MUTED, line=dict(width=3))))
            fig.add_trace(go.Scatter(x=rr.race_slug, y=rr.position, name="Finish", mode="lines+markers",
                                     line=dict(color=col, width=2.5), marker=dict(size=9),
                                     text=rr.reason_retired, hovertemplate="%{x}: P%{y}<extra></extra>"))
            dnf = rr[rr.position.isna()]
            if not dnf.empty:
                fig.add_trace(go.Scatter(x=dnf.race_slug, y=[22] * len(dnf), mode="markers", name="DNF", marker=dict(symbol="x", size=11, color=ui.F1_RED),
                                         text=dnf.reason_retired, hovertemplate="%{x}: DNF (%{text})<extra></extra>"))
            fig.update_layout(title=f"{y}: grid and finish, race by race", yaxis=dict(autorange="reversed", title="Position", dtick=5), hovermode="x unified")
            ui.show(fig, 380, key="season_res")
            hh = D.q("""select h.round, d.name as teammate, h.quali_gap_raw from marts.teammate_h2h h join staging.stg_drivers d on d.driver_id=h.teammate_id
                        where h.driver_id = ? and h.year = ? and abs(h.quali_gap_raw) < 3 order by round""", (did, y))
            if not hh.empty:
                fig = go.Figure(go.Bar(x=hh["round"], y=-hh.quali_gap_raw, marker_color=np.where(hh.quali_gap_raw < 0, col, ui.MUTED),
                                       customdata=hh.teammate, hovertemplate="R%{x} vs %{customdata}: %{y:+.3f}%<extra></extra>"))
                fig.update_layout(title=f"{y}: qualifying gap to teammate (positive = faster)", xaxis_title="Round", yaxis_title="% of lap time")
                ui.show(fig, 300, key="season_q")
    if t4.open:
        with t4:
            if rh.empty:
                st.info("No rating history.")
            else:
                fig = go.Figure(go.Scatter(x=rh.year + rh["round"] / 25, y=rh.rating, mode="lines", line=dict(color=col, width=2.5),
                                           hovertemplate="%{x:.0f}: %{y:.0f}<extra></extra>"))
                fig.add_hline(y=1500, line=dict(color=ui.GRID, dash="dot"), annotation_text="start (1500)")
                fig.update_layout(title="Teammate Elo rating through the career", xaxis_title="Season", yaxis_title="Rating")
                ui.show(fig, 360, key="rating_one")
                st.page_link("views/ratings.py", label="How the rating works, and the full leaderboard")

else:  # ------------------------------------------------------------- compare
    default = [d for d in ["max-verstappen", "lewis-hamilton"] if d in ids] or ids[:2]
    links.many("drv_many", "drivers", ids, default, 4, name=str)
    sel = c3.multiselect("Drivers (2–4)", ids, format_func=label.get, max_selections=4, key="drv_many")
    if len(sel) < 2:
        st.info("Pick at least two drivers.")
        st.stop()
    cc = career.set_index("driver_id").loc[sel].reset_index()
    colors = {d: ui.COMPARE[i] for i, d in enumerate(sel)}
    names = dict(zip(cc.driver_id, cc.driver_name))

    metrics = [("titles", "Titles"), ("starts", "Starts"), ("wins", "Wins"), ("podiums", "Podiums"), ("poles", "Poles"), ("points", "Points"),
               ("win_pct", "Win %")]
    tbl = cc.set_index("driver_name")[[m for m, _ in metrics]].rename(columns=dict(metrics)).T
    tbl.loc["Teammate quali H2H %"] = (cc.quali_h2h_won / cc.quali_h2h_n * 100).round(1).values
    tbl.loc["Mechanical DNFs"] = cc.mechanical_dnfs.values
    st.dataframe(tbl, width="stretch")

    ui.title(" vs ".join(label[d].split(" (")[0] for d in sel))
    ta, tb, tc = links.tabs(["Head to head", "Careers side by side", "Ratings"], "cmp_tab")
    if ta.open:
        with ta:
            if len(sel) == 2:
                a, b = sel
                same = D.q("""select a.year, a.round, a.race_slug, a.position pa, b.position pb, a.quali_position qa, b.quali_position qb,
                                     a.constructor_id = b.constructor_id as teammates
                              from marts.fct_results a join marts.fct_results b on a.race_key=b.race_key and a.session='R' and b.session='R'
                              where a.driver_id = ? and b.driver_id = ? order by a.race_key""", (a, b))
                if same.empty:
                    st.info(f"{names[a]} and {names[b]} never raced each other.")
                else:
                    both = same.dropna(subset=["pa", "pb"])
                    qb = same.dropna(subset=["qa", "qb"])
                    ui.kpis([(str(len(same)), "Races together", None),
                             (f"{(both.pa < both.pb).sum()}–{(both.pa > both.pb).sum()}", f"Finished ahead ({names[a].split()[-1]}–{names[b].split()[-1]})", colors[a]),
                             (f"{(qb.qa < qb.qb).sum()}–{(qb.qa > qb.qb).sum()}", "Out-qualified", colors[a]),
                             (str(int(same.teammates.sum())), "Races as teammates", colors[b])])
                    yr = both.groupby("year").apply(lambda g: (g.pa < g.pb).mean() * 100, include_groups=False).reset_index(name="pct")
                    fig = go.Figure(go.Bar(x=yr.year, y=yr.pct - 50, base=50, marker_color=np.where(yr.pct >= 50, colors[a], colors[b]),
                                           hovertemplate="%{x}: " + names[a].split()[-1] + " ahead in %{y:.0f}%<extra></extra>"))
                    fig.update_layout(title=f"Share of races {names[a]} finished ahead, by season", yaxis=dict(range=[0, 100], title="%"))
                    fig.add_hline(y=50, line=dict(color=ui.MUTED, dash="dot"))
                    ui.show(fig, 320, key="h2h_year")
            else:
                st.caption("Pick exactly two drivers for a race-by-race head to head. With more, compare careers and ratings in the next tabs.")
    if tb.open:
        with tb:
            ds = D.q(f"select * from marts.driver_season where driver_id in ({','.join(['?'] * len(sel))}) order by year", tuple(sel))
            links.choice("cmp_align", "align", ["Season", "Career year"], always=False)
            align = st.radio("Align by", ["Season", "Career year"], horizontal=True, key="cmp_align")
            metrics = ["championship_points", "wins", "poles", "podiums", "championship_position", "avg_finish"]
            links.choice("cmp_metric", "metric", metrics, always=False)
            metric = st.selectbox("Metric", metrics,
                                  format_func=lambda m: m.replace("_", " ").capitalize(), key="cmp_metric")
            fig = go.Figure()
            for d in sel:
                s = ds[ds.driver_id == d].copy()
                x = s.year if align == "Season" else s.year - s.year.min() + 1
                fig.add_trace(go.Scatter(x=x, y=s[metric], name=names[d], mode="lines+markers", line=dict(color=colors[d], width=2.5)))
                if metric in ("wins", "poles", "podiums", "championship_points"):
                    fig.add_trace(go.Scatter(x=x, y=s[metric].cumsum(), name=names[d] + " (running total)", mode="lines",
                                             line=dict(color=colors[d], width=1.5, dash="dot"), yaxis="y2", visible="legendonly"))
            fig.update_layout(xaxis_title=align, yaxis_title=metric.replace("_", " "), hovermode="x unified",
                              yaxis2=dict(overlaying="y", side="right", showgrid=False, title="Running total"),
                              yaxis_autorange="reversed" if metric in ("championship_position", "avg_finish") else True)
            ui.show(fig, 400, key="cmp_series")
    if tc.open:
        with tc:
            rh = D.q(f"select * from marts.driver_rating_history where driver_id in ({','.join(['?'] * len(sel))}) order by race_key", tuple(sel))
            fig = go.Figure()
            for d in sel:
                s = rh[rh.driver_id == d]
                fig.add_trace(go.Scatter(x=s.year + s["round"] / 25, y=s.rating, name=names[d], mode="lines", line=dict(color=colors[d], width=2.5)))
            fig.update_layout(title="Teammate Elo rating", xaxis_title="Season", yaxis_title="Rating", hovermode="x unified")
            ui.show(fig, 380, key="cmp_rating")
