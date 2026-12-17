"""Strategy & car performance: tyre degradation, car speed profile, pit crews, reliability, development."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, ui

ui.page("Strategy & car performance", "Tyres · speed profile · pit crews · reliability · development")
years = D.seasons()
year = st.selectbox("Season", years, key="sc_year")
cs = D.q("select constructor_id, constructor_name, color, championship_position from marts.constructor_season where year = ? order by championship_position", (year,))
colors = dict(zip(cs.constructor_name, cs.color))

t1, t2, t3, t4, t5 = st.tabs(["Car development", "Speed profile", "Tyre degradation", "Pit crews", "Reliability"])

with t1:
    qg = D.q("select * from marts.quali_gap_by_race where year = ? and gap_to_pole_pct < 3 order by round", (year,))
    teams = cs.constructor_id.tolist()
    sel = st.multiselect("Teams", teams, default=teams[:5], format_func=dict(zip(cs.constructor_id, cs.constructor_name)).get, key="sc_teams")
    smooth = st.toggle("Three-race rolling average", value=True, key="sc_smooth")
    fig = go.Figure()
    for t in sel:
        s = qg[qg.constructor_id == t].sort_values("round")
        y = s.gap_to_pole_pct.rolling(3, min_periods=1).mean() if smooth else s.gap_to_pole_pct
        fig.add_trace(go.Scatter(x=s["round"], y=y, name=s.constructor_name.iloc[0] if len(s) else t, mode="lines+markers",
                                 line=dict(color=s.color.iloc[0] if len(s) else None, width=2.5)))
    fig.update_layout(title="Qualifying gap to pole by round, best car of each team", xaxis_title="Round",
                      yaxis=dict(title="% off pole", autorange="reversed"), hovermode="x unified")
    ui.show(fig, 440, key="sc_dev")

laps_year = D.has_laps(year)
with t2:
    sp = D.q("select * from marts.team_speed_profile where year = ?", (year,)) if laps_year else None
    if sp is None or sp.empty:
        ui.no_laps_note()
    else:
        agg = sp.groupby("team").agg(top=("top_speed_delta", "median"), s1=("s1_gap_pct", "median"), s2=("s2_gap_pct", "median"),
                                     s3=("s3_gap_pct", "median"), lap=("lap_gap_pct", "median")).reset_index()
        tc = D.q("select team, any_value(team_color) c from raw.ff1_results where year = ? group by 1", (year,)).set_index("team").c.to_dict()
        fig = go.Figure(go.Scatter(x=agg.top, y=agg.lap, mode="markers+text", text=agg.team, textposition="top center",
                                   marker=dict(size=16, color=[tc.get(t, ui.MUTED) for t in agg.team], line=dict(color=ui.BG, width=2)),
                                   hovertemplate="%{text}<br>top speed %{x:+.1f} km/h vs best<br>lap %{y:.2f}% off<extra></extra>"))
        fig.update_layout(title="Straight-line speed vs overall pace (qualifying, season median)", xaxis_title="Speed-trap deficit to the fastest car (km/h)",
                          yaxis=dict(title="Lap-time gap (%)", autorange="reversed"))
        ui.show(fig, 440, key="sc_speed")
        hm = agg.set_index("team")[["s1", "s2", "s3"]].sort_values("s1")
        fig = go.Figure(go.Heatmap(z=hm.values, x=["Sector 1", "Sector 2", "Sector 3"], y=hm.index, colorscale=[[0, "#3671C6"], [0.5, "#1F1F27"], [1, "#E10600"]],
                                   text=np.round(hm.values, 2), texttemplate="%{text}%", hovertemplate="%{y} · %{x}: %{z:.2f}% off the best<extra></extra>"))
        fig.update_layout(title="Where each car is fast: median gap to the best sector time (%)")
        ui.show(fig, 420, key="sc_sectors")

with t3:
    deg = D.q("select * from marts.stint_degradation where year = ?", (year,)) if laps_year else None
    if deg is None or deg.empty:
        ui.no_laps_note()
    else:
        comp = st.radio("Compound", ["SOFT", "MEDIUM", "HARD"], index=1, horizontal=True, key="sc_comp")
        d = deg[(deg.compound == comp) & deg.deg_s_per_lap.between(-0.2, 0.4)]
        order = d.groupby("team").deg_s_per_lap.median().sort_values().index
        tc = D.q("select team, any_value(team_color) c from raw.ff1_results where year = ? group by 1", (year,)).set_index("team").c.to_dict()
        fig = go.Figure()
        for t in order:
            s = d[d.team == t]
            fig.add_trace(go.Box(y=s.deg_s_per_lap, name=t, marker_color=tc.get(t, ui.MUTED), boxpoints="outliers"))
        fig.update_layout(title=f"Tyre degradation on the {comp.lower()} tyre, every stint of {year} (lower is better)",
                          yaxis_title="Fuel-corrected seconds lost per lap of tyre age", showlegend=False)
        ui.show(fig, 440, key="sc_deg")

with t4:
    pc = D.q("select * from marts.pit_crew_season where year = ? order by median_delta_s", (year,))
    if pc.empty:
        st.info("No pit-stop data for this season (F1DB records pit stops from 1994).")
    else:
        fig = go.Figure(go.Bar(y=pc.constructor_name, x=pc.median_delta_s, orientation="h", marker_color=pc.color,
                               customdata=np.stack([pc.stops, pc.slow_stops, pc.p10_delta_s], axis=1),
                               hovertemplate="%{y}: %{x:+.2f}s median<br>%{customdata[0]} stops · %{customdata[1]} slow · best 10%: %{customdata[2]:+.2f}s<extra></extra>"))
        fig.add_vline(x=0, line=dict(color=ui.MUTED, dash="dot"))
        fig.update_layout(title="Pit-lane time vs each race's median (negative = faster crew)", xaxis_title="Seconds", yaxis=dict(autorange="reversed"))
        ui.show(fig, 420, key="sc_pit")

with t5:
    re = D.q("select * from marts.reliability_by_engine where year = ? order by mechanical_dnf_pct", (year,))
    c1, c2 = st.columns(2)
    with c1:
        fig = go.Figure(go.Bar(y=re.engine, x=re.mechanical_dnf_pct, orientation="h", marker_color=ui.F1_RED,
                               customdata=np.stack([re.mechanical_dnfs, re.starts, re.teams], axis=1),
                               hovertemplate="%{y}: %{x:.1f}% (%{customdata[0]}/%{customdata[1]})<br>%{customdata[2]}<extra></extra>"))
        fig.update_layout(title=f"{year}: mechanical retirements by engine", xaxis_title="% of starts", yaxis=dict(autorange="reversed"))
        ui.show(fig, 360, key="sc_rel_eng")
    with c2:
        tr = D.q("select constructor_name, color, mechanical_dnf_pct, mechanical_dnfs, starts from marts.constructor_season where year = ? order by mechanical_dnf_pct", (year,))
        fig = go.Figure(go.Bar(y=tr.constructor_name, x=tr.mechanical_dnf_pct, orientation="h", marker_color=tr.color,
                               customdata=np.stack([tr.mechanical_dnfs, tr.starts], axis=1),
                               hovertemplate="%{y}: %{x:.1f}% (%{customdata[0]}/%{customdata[1]})<extra></extra>"))
        fig.update_layout(title=f"{year}: mechanical retirements by team", xaxis_title="% of starts", yaxis=dict(autorange="reversed"))
        ui.show(fig, 360, key="sc_rel_team")
    hist = D.q("select year, sum(mechanical_dnfs) * 100.0 / sum(starts) as pct from marts.reliability_by_engine group by 1 order by 1")
    fig = go.Figure(go.Scatter(x=hist.year, y=hist.pct, mode="lines", line=dict(color=ui.F1_RED, width=2.5), fill="tozeroy", fillcolor="rgba(225,6,0,0.12)"))
    fig.update_layout(title="How reliable F1 has become: mechanical retirements per start, 1950–today", yaxis_title="% of starts")
    ui.show(fig, 300, key="sc_rel_hist")
