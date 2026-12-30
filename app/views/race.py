"""Race explorer: any Grand Prix since 1950; lap, strategy and telemetry views from 2018."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, links, race3d, ui


def _brake_zones(dist, brake):
    zones, start = [], None
    for d, b in zip(dist, brake):
        if b and start is None:
            start = d
        elif not b and start is not None:
            zones.append((start, d)); start = None
    return zones


ui.page("Races", "Every Grand Prix since 1950, down to the lap", "race")
years = D.seasons()
c1, c2 = st.columns([1, 3])
links.choice("race_year", "year", years, name=str)
year = c1.selectbox("Season", years, key="race_year")
races = D.q("select distinct round, race_key, official_name, race_slug, race_date from marts.fct_results where year = ? and session='R' order by round", (year,))
links.choice("race_round", "round", races["round"].tolist()[::-1], name=str, parent=year)
rnd = c2.selectbox("Grand Prix", races["round"].tolist()[::-1], format_func=lambda r: f"R{r} · {races.set_index('round').loc[r, 'official_name']}", key="race_round")
race = races.set_index("round").loc[rnd]
rk = int(race.race_key)

res = D.q("""select position, position_text, driver_id, driver_name, driver_code, constructor_name, constructor_color, grid, laps, points,
                    race_time_s, reason_retired, quali_position from marts.fct_results where race_key = ? and session = 'R'
             order by position nulls last, laps desc""", (rk,))
q = D.q("""select q.position, d.name driver_name, d.abbreviation code, c.name team, c.color, q.q1_s, q.q2_s, q.q3_s, q.best_s, q.deepest_session
           from staging.stg_qualifying q left join staging.stg_drivers d using (driver_id) left join staging.stg_constructors c using (constructor_id)
           where q.race_key = ? order by q.position nulls last""", (rk,))
fl = D.q("select d.name, f.time, f.lap from raw.f1db_fastest_laps f left join staging.stg_drivers d on d.driver_id = f.driverId "
         "where f.year = ? and f.round = ? and try_cast(f.position as int) = 1", (year, rnd))
w = D.q("select * from raw.ff1_weather where year = ? and round = ? and session = 'R'", (year, rnd))

win = res.iloc[0]
pole = q.iloc[0] if not q.empty else None
items = [(win.driver_name, f"Winner · {win.constructor_name} · from P{int(win.grid) if win.grid == win.grid else '–'}", win.constructor_color)]
if pole is not None:
    items.append((pole.driver_name, f"Pole · {ui.fmt_lap(pole.best_s)}", pole.color))
if not fl.empty:
    items.append((fl.name.iloc[0], f"Fastest lap · {fl.time.iloc[0]}" + (f" (lap {int(fl.lap.iloc[0])})" if fl.lap.iloc[0] == fl.lap.iloc[0] else ""), None))
items.append((f"{int((res.reason_retired.notna()).sum())}", "Retirements", None))
if not w.empty:
    items.append((f"{w.track_temp_c.iloc[0]:.0f}°C", f"Track · air {w.air_temp_c.iloc[0]:.0f}°C" + (" · rain" if w.rainfall.iloc[0] else ""), None))
ui.kpis(items)
st.write("")

laps_ok = D.has_laps(year) and D.q("select count(*) n from raw.ff1_laps where year=? and round=? and session='R'", (year, rnd)).n.iloc[0] > 0
ui.title(f"{race.official_name}")
if D.q("select count(*) n from raw.ff1_telemetry where year = ? and round = ?", (year, rnd)).n.iloc[0]:
    full = race3d.race(int(year), int(rnd)) is not None
    if full:
        st.page_link("views/report.py", label="Read the race report", query_params={"year": str(year), "round": str(rnd)})
    st.page_link("views/lab.py", label="Replay the whole race in 3D" if full else "Watch this weekend's fastest laps in the 3D Lab",
                 query_params={"year": str(year), "round": str(rnd), **({"show": "race"} if full else {})})
tabs = links.tabs(["Results", "Qualifying", "Lap chart & gaps", "Strategy & pace", "Telemetry", "Weekend"], "race_tab")

if tabs[0].open:
    with tabs[0]:
        c1, c2 = st.columns([1.1, 1])
        with c1:
            t = res.assign(Pos=res.position_text, Grid=res.grid, Driver=res.driver_name, Team=res.constructor_name, Laps=res.laps,
                           Time=res.race_time_s.map(lambda s: ui.fmt_lap(s) if s == s else ""), Pts=res.points, Status=res.reason_retired.fillna("Finished"))
            st.dataframe(t[["Pos", "Grid", "Driver", "Team", "Laps", "Time", "Pts", "Status"]], hide_index=True, width="stretch", height=560)
        with c2:
            fin = res.dropna(subset=["position"])
            fin = fin[fin.grid > 0]
            fig = go.Figure()
            for r in fin.itertuples():
                fig.add_trace(go.Scatter(x=["Grid", "Finish"], y=[r.grid, r.position], mode="lines+markers+text", line=dict(color=r.constructor_color, width=2.2),
                                         text=["", f" {r.driver_code or r.driver_name.split()[-1][:3].upper()}"], textposition="middle right",
                                         textfont=dict(color=r.constructor_color, size=11), showlegend=False,
                                         hovertemplate=f"{r.driver_name}: P{int(r.grid)} → P{int(r.position)}<extra></extra>"))
            fig.update_layout(title="Grid to finish", yaxis=dict(range=[len(res) + 0.6, 0.4], dtick=1, showgrid=False, zeroline=False), xaxis=dict(showgrid=False))
            ui.show(fig, 560, key="slope")

if tabs[1].open:
    with tabs[1]:
        if q.empty:
            st.info("No qualifying data.")
        else:
            qq = q.dropna(subset=["best_s"]).copy()
            best = qq.best_s.min()
            # compare everyone in the deepest session they reached against that session's best
            sess = {1: "q1_s", 2: "q2_s", 3: "q3_s"}
            def gap(r):
                s = sess.get(r.deepest_session)
                return (r[s] - qq[s].min()) if s and r[s] == r[s] else r.best_s - best
            qq["gap"] = qq.apply(gap, axis=1)
            qq = qq.sort_values(["position"])
            fig = go.Figure(go.Bar(y=qq.driver_name, x=qq.gap, orientation="h", marker_color=qq.color,
                                   text=["POLE" if g == 0 else f"+{g:.3f}" for g in qq.gap], textposition="outside",
                                   customdata=np.stack([qq.team, qq.best_s.map(ui.fmt_lap)], axis=1),
                                   hovertemplate="%{y} · %{customdata[0]}<br>%{customdata[1]} (+%{x:.3f}s)<extra></extra>"))
            fig.update_layout(title="Gap to the fastest time in the deepest session each driver reached", xaxis_title="Seconds", yaxis=dict(autorange="reversed"))
            ui.show(fig, max(360, 24 * len(qq) + 80), key="qgap")
            st.dataframe(qq.assign(Q1=qq.q1_s.map(ui.fmt_lap), Q2=qq.q2_s.map(ui.fmt_lap), Q3=qq.q3_s.map(ui.fmt_lap))
                         [["position", "driver_name", "team", "Q1", "Q2", "Q3"]].rename(columns={"position": "Pos", "driver_name": "Driver", "team": "Team"}),
                         hide_index=True, width="stretch")

laps = D.q("""select l.*, r.team_color from raw.ff1_laps l left join raw.ff1_results r using (year, round, session, driver)
              where l.year = ? and l.round = ? and l.session = 'R' order by driver, lap_number""", (year, rnd)) if laps_ok else pd.DataFrame()
if not laps.empty:
    laps["team_color"] = laps.team_color.fillna(ui.MUTED)
    order = res.driver_code.dropna().tolist()
    colors = laps.groupby("driver").team_color.first().to_dict()

if tabs[2].open:
    with tabs[2]:
        if laps.empty:
            ui.no_laps_note()
        else:
            seen = {}
            fig = go.Figure()
            for d in order[::-1]:
                s = laps[laps.driver == d]
                if s.empty:
                    continue
                col = colors.get(d, ui.MUTED)
                dash = "dot" if seen.get(col) else "solid"; seen[col] = True
                fig.add_trace(go.Scatter(x=s.lap_number, y=s.position, name=d, mode="lines", line=dict(color=col, width=2, dash=dash),
                                         hovertemplate=d + " · lap %{x}: P%{y}<extra></extra>"))
            fig.update_layout(title="Running order, lap by lap", yaxis=dict(autorange="reversed", dtick=2, title="Position"), xaxis_title="Lap")
            ui.show(fig, 520, key="lapchart")
            # gap to leader from lap end times
            laps["end_s"] = laps.lap_start_s + laps.lap_time_s
            lead = laps.groupby("lap_number").end_s.min()
            laps["gap_s"] = laps.end_s - laps.lap_number.map(lead)
            top = order[:8]
            links.many("gap_drv", "gaps", order, top, name=str, always=False, parent=rk)
            sel = st.multiselect("Drivers in the gap chart", order, key="gap_drv")
            fig = go.Figure()
            for d in sel:
                s = laps[laps.driver == d]
                fig.add_trace(go.Scatter(x=s.lap_number, y=s.gap_s, name=d, mode="lines", line=dict(color=colors.get(d), width=2)))
            fig.update_layout(title="Gap to the leader (seconds)", yaxis=dict(autorange="reversed", title="Seconds behind"), xaxis_title="Lap", hovermode="x unified")
            ui.show(fig, 400, key="gaps")

if tabs[3].open:
    with tabs[3]:
        if laps.empty:
            ui.no_laps_note()
        else:
            st_ = laps.dropna(subset=["stint"]).groupby(["driver", "stint"]).agg(compound=("compound", "first"), start=("lap_number", "min"),
                                                                                 end=("lap_number", "max"), age=("tyre_life", "min")).reset_index()
            fig = go.Figure()
            for comp, g in st_.groupby("compound"):
                fig.add_trace(go.Bar(y=g.driver, x=g.end - g.start + 1, base=g.start - 1, orientation="h", name=comp.title(),
                                     marker=dict(color=ui.TYRE.get(comp, ui.MUTED), line=dict(color=ui.BG, width=2)),
                                     customdata=np.stack([g.start, g.end, g.age], axis=1),
                                     hovertemplate="%{y} · " + comp.title() + "<br>laps %{customdata[0]}–%{customdata[1]} · tire age at start %{customdata[2]}<extra></extra>"))
            fig.update_layout(title="Tire strategy (finishing order)", barmode="overlay", xaxis_title="Lap",
                              yaxis=dict(categoryorder="array", categoryarray=order[::-1]))
            ui.show(fig, max(380, 22 * len(order) + 80), key="strategy")
            clean = laps[(~laps.pit_in) & (~laps.pit_out) & (laps.track_status == "1") & laps.lap_time_s.notna() & (laps.lap_number > 1)]
            clean = clean[clean.lap_time_s < clean.groupby("driver").lap_time_s.transform("median") * 1.07]
            top10 = [d for d in order[:10] if d in set(clean.driver)]
            fig = go.Figure()
            rng = np.random.default_rng(0)
            for i, d in enumerate(top10):
                s = clean[clean.driver == d]
                fig.add_trace(go.Box(x=[i] * len(s), y=s.lap_time_s, name=d, boxpoints=False, line=dict(color=colors.get(d), width=2),
                                     fillcolor="rgba(0,0,0,0)", width=0.6, hoverinfo="skip", showlegend=False))
                fig.add_trace(go.Scatter(x=i + rng.uniform(-0.22, 0.22, len(s)), y=s.lap_time_s, mode="markers", showlegend=False,
                                         marker=dict(size=5, color=[ui.TYRE.get(c, ui.MUTED) for c in s.compound], opacity=0.85),
                                         customdata=np.stack([s.lap_number, s.compound.fillna("")], axis=1),
                                         hovertemplate=d + " · lap %{customdata[0]}: %{y:.3f}s · %{customdata[1]}<extra></extra>"))
            fig.update_layout(title="Race pace: every clean lap of the top ten (dots colored by tyre)", yaxis_title="Lap time (s)",
                              xaxis=dict(tickvals=list(range(len(top10))), ticktext=top10, showgrid=False))
            ui.show(fig, 420, key="pace")
            deg = D.q("select * from marts.stint_degradation where year=? and round=? order by deg_s_per_lap", (year, rnd))
            if not deg.empty:
                fig = go.Figure()
                for comp, g in deg.groupby("compound"):
                    fig.add_trace(go.Scatter(x=g.laps, y=g.deg_s_per_lap, mode="markers+text", name=comp.title(), text=g.driver, textposition="top center",
                                             marker=dict(size=10, color=ui.TYRE.get(comp)), textfont=dict(size=10, color=ui.MUTED)))
                fig.update_layout(title="Tire degradation per stint (fuel-corrected seconds lost per lap of tire age)", xaxis_title="Stint length (clean laps)",
                                  yaxis_title="s / lap")
                ui.show(fig, 380, key="deg")

if tabs[4].open:
    with tabs[4]:
        with_tel = D.q("select session from raw.ff1_telemetry where year=? and round=? group by 1 having count(distinct driver) > 1 order by 1", (year, rnd)).session.tolist()
        tel_ok = laps_ok and bool(with_tel)
        if not tel_ok:
            ui.no_laps_note()
        else:
            c1, c2, c3 = st.columns(3)
            links.choice("tel_s", "session", with_tel, always=tabs[4].open)
            ses = c1.radio("Session", with_tel, horizontal=True, format_func=lambda s: "Qualifying" if s == "Q" else "Race", key="tel_s")
            avail = D.q("select driver, min(lap_time_s) t from raw.ff1_telemetry where year=? and round=? and session=? group by 1 order by t", (year, rnd, ses))
            drv = avail.driver.tolist()
            links.choice("tel_a", "a", drv, name=str, always=tabs[4].open, parent=(rk, ses))
            links.choice("tel_b", "b", drv, drv[min(1, len(drv) - 1)], name=str, always=tabs[4].open, parent=(rk, ses))
            a = c2.selectbox("Driver A", drv, key="tel_a")
            b = c3.selectbox("Driver B", drv, key="tel_b")
            tl = D.q("select * from raw.ff1_telemetry where year=? and round=? and session=? and driver in (?, ?) order by driver, distance_m", (year, rnd, ses, a, b))
            ta, tb = tl[tl.driver == a], tl[tl.driver == b]
            tcol = D.q("select driver, team_color from raw.ff1_results where year=? and round=? and session=? and driver in (?,?)", (year, rnd, ses, a, b)).set_index("driver").team_color.to_dict()
            ca, cb = tcol.get(a, "#3671C6"), tcol.get(b, "#FFC906")
            if ca == cb:
                cb = ui.RB_YELLOW
            n = min(len(ta), len(tb))
            ta, tb = ta.iloc[:n].reset_index(drop=True), tb.iloc[:n].reset_index(drop=True)
            delta = ta.time_s - tb.time_s
            st.caption(f"Fastest laps: **{a}** {ui.fmt_lap(ta.lap_time_s.iloc[0])} vs **{b}** {ui.fmt_lap(tb.lap_time_s.iloc[0])} "
                       f"(gap {ta.lap_time_s.iloc[0] - tb.lap_time_s.iloc[0]:+.3f}s)")
            cm, ct = st.columns([1, 1.7])
            with cm:
                mini = (ta.distance_m // 200).astype(int)
                faster = pd.Series(np.where(ta.speed.groupby(mini).transform("mean") >= tb.speed.groupby(mini).transform("mean"), a, b))
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=ta.x, y=ta.y, mode="lines", line=dict(color="#3A3A45", width=14), hoverinfo="skip", showlegend=False))
                for who, colr in [(a, ca), (b, cb)]:
                    m = faster == who
                    fig.add_trace(go.Scatter(x=ta.x.where(m), y=ta.y.where(m), mode="lines", line=dict(color=colr, width=6), name=f"{who} faster",
                                             connectgaps=False, hoverinfo="skip"))
                fig.update_layout(title="Who carried more speed, per 200 m", xaxis=dict(visible=False), yaxis=dict(visible=False, scaleanchor="x"),
                                  legend=dict(orientation="h", y=-0.05))
                ui.show(fig, 480, key="trackmap")
            with ct:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=ta.distance_m, y=ta.speed, name=a, line=dict(color=ca, width=1.8)))
                fig.add_trace(go.Scatter(x=tb.distance_m, y=tb.speed, name=b, line=dict(color=cb, width=1.8)))
                fig.add_trace(go.Scatter(x=ta.distance_m, y=delta, name=f"{a} vs {b} (s)", yaxis="y2", line=dict(color="#FFFFFF", width=1.4)))
                for d0, d1 in _brake_zones(ta.distance_m, ta.brake):
                    fig.add_vrect(x0=d0, x1=d1, fillcolor=ui.F1_RED, opacity=0.08, line_width=0)
                fig.update_layout(title="Speed trace (red bands: braking) and running time delta", xaxis_title="Distance (m)",
                                  yaxis=dict(title="km/h", domain=[0.32, 1]), yaxis2=dict(title="Δ s", domain=[0, 0.25], zeroline=True),
                                  hovermode="x unified", legend=dict(orientation="h", y=-0.22))
                ui.show(fig, 480, key="speed")
            fig = go.Figure()
            for who, df_, colr in [(a, ta, ca), (b, tb, cb)]:
                fig.add_trace(go.Scatter(x=df_.distance_m, y=df_.throttle, name=f"{who} throttle", line=dict(color=colr, width=1.4)))
                fig.add_trace(go.Scatter(x=df_.distance_m, y=df_.gear * 12.5, name=f"{who} gear (×12.5)", line=dict(color=colr, width=1, dash="dot"), visible="legendonly"))
            fig.update_layout(title="Throttle (%)", xaxis_title="Distance (m)", hovermode="x unified")
            ui.show(fig, 260, key="throttle")

if tabs[5].open:
    with tabs[5]:
        pr = D.q("""select p.session, p.position, d.name driver_name, c.name team, c.color from staging.stg_practice p
                    left join staging.stg_drivers d using (driver_id) left join staging.stg_constructors c using (constructor_id)
                    where p.race_key = ? and p.position is not null""", (rk,))
        if pr.empty:
            st.info("No practice data for this race.")
        else:
            qq = q[["driver_name", "position"]].assign(session="Quali", team=None)
            rr = res[["driver_name", "position"]].assign(session="Race")
            allp = pd.concat([pr, qq, rr], ignore_index=True).dropna(subset=["position"])
            cols = pr.groupby("driver_name").color.first().to_dict()
            top = res.dropna(subset=["position"]).driver_name.head(10).tolist()
            sessions = [s for s in ["FP1", "FP2", "FP3", "FP4", "Quali", "Race"] if s in allp.session.unique()]
            fig = go.Figure()
            for d in top:
                s = allp[allp.driver_name == d].set_index("session").reindex(sessions)
                fig.add_trace(go.Scatter(x=sessions, y=s.position, name=d, mode="lines+markers", line=dict(color=cols.get(d), width=2.2)))
            fig.update_layout(title="The weekend for the top ten finishers", yaxis=dict(autorange="reversed", title="Position", dtick=2), hovermode="x unified")
            ui.show(fig, 420, key="weekend")
        lr = D.q("select * from marts.long_run_vs_race where race_key = ? order by lr_gap_pct", (rk,)) if laps_ok or D.has_laps(year) else None
        st.markdown("**Did practice tell the truth?** Long-run pace in practice next to real race pace")
        if lr is None or lr.empty:
            st.caption("No practice long runs for this race (lap data starts in 2018; practice laps load after race sessions).")
        else:
            tc = D.q("select driver, any_value(team_color) c from raw.ff1_results where year = ? and round = ? group by 1", (year, rnd)).set_index("driver").c.to_dict()
            both = lr.dropna(subset=["race_gap_pct"]).query("race_representative")
            c1, c2 = st.columns([1.2, 1])
            with c1:
                fig = go.Figure(go.Bar(y=lr.driver[::-1], x=lr.lr_gap_pct[::-1], orientation="h", marker_color=[tc.get(d, ui.MUTED) for d in lr.driver[::-1]],
                                       text=[f"+{v:.2f}%  {n} laps {c[0]}" for v, n, c in zip(lr.lr_gap_pct[::-1], lr.lr_laps[::-1], lr.lr_compound[::-1])],
                                       textposition="outside",
                                       customdata=np.stack([lr.lr_session[::-1], lr.lr_med_s[::-1].map(ui.fmt_lap), lr.lr_deg[::-1].round(3)], axis=1),
                                       hovertemplate="%{y} · %{customdata[0]}<br>median %{customdata[1]} · deg %{customdata[2]} s/lap<extra></extra>"))
                fig.update_layout(title="Longest practice run: gap to the best", xaxis_title="% slower", showlegend=False)
                ui.show(fig, max(380, 22 * len(lr) + 90), key="lr_bar")
            with c2:
                if len(both) >= 4:
                    rho = both[["lr_rank", "race_rank"]].rank().corr(method="pearson").iloc[0, 1]
                    fig = go.Figure(go.Scatter(x=both.lr_gap_pct, y=both.race_gap_pct, mode="markers+text", text=both.driver, textposition="top center",
                                               marker=dict(size=11, color=[tc.get(d, ui.MUTED) for d in both.driver])))
                    m = float(max(both.lr_gap_pct.max(), both.race_gap_pct.max())) * 1.05
                    fig.add_trace(go.Scatter(x=[0, m], y=[0, m], mode="lines", line=dict(color=ui.MUTED, dash="dot"), hoverinfo="skip"))
                    fig.update_layout(title=f"Practice vs race (rank correlation {rho:.2f})", xaxis_title="Long-run gap %", yaxis_title="Race-pace gap %", showlegend=False)
                    ui.show(fig, max(380, 22 * len(lr) + 90), key="lr_scatter")
                    st.caption("On the dotted line, Friday's long run predicted the race exactly. Fuel loads and engine modes in practice are unknown, so read it as an indicator.")
                else:
                    st.caption("Race pace is needed for at least four of these drivers to compare.")
        ps = D.q("select d.name driver, c.name team, c.color, p.lap, p.pit_lane_s from staging.stg_pit_stops p left join staging.stg_drivers d using (driver_id) "
                 "left join staging.stg_constructors c using (constructor_id) where p.race_key = ? order by pit_lane_s", (rk,))
        if not ps.empty:
            st.markdown("**Pit stops (pit-lane time)**")
            st.dataframe(ps.drop(columns="color").rename(columns=str.title), hide_index=True, width="stretch", height=300)

