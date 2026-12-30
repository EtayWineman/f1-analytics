"""Strategy & car performance: tire degradation, car speed profile, pit crews, reliability, development, weather."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, links, ui

ui.page("Car and strategy", "Development, speed, tires, pit stops, reliability and weather", "strategy")
years = D.seasons()
links.choice("sc_year", "year", years, name=str)
year = st.selectbox("Season", years, key="sc_year")
cs = D.q("select constructor_id, constructor_name, color, championship_position from marts.constructor_season where year = ? order by championship_position", (year,))
colors = dict(zip(cs.constructor_name, cs.color))

t1, t2, t3, t4, t5, t6 = links.tabs(["Car development", "Speed profile", "Tire degradation", "Pit crews", "Reliability", "Weather"], "sc_tab")

if t1.open:
    with t1:
        qg = D.q("select * from marts.quali_gap_by_race where year = ? and gap_to_pole_pct < 3 order by round", (year,))
        teams = cs.constructor_id.tolist()
        links.many("sc_teams", "teams", teams, teams[:5], name=str, always=False, parent=year)
        sel = st.multiselect("Teams", teams, format_func=dict(zip(cs.constructor_id, cs.constructor_name)).get, key="sc_teams")
        links.flag("sc_smooth", "smooth", True)
        smooth = st.toggle("Three-race rolling average", key="sc_smooth")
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
if t2.open:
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

if t3.open:
    with t3:
        deg = D.q("select * from marts.stint_degradation where year = ?", (year,)) if laps_year else None
        if deg is None or deg.empty:
            ui.no_laps_note()
        else:
            links.choice("sc_comp", "compound", ["SOFT", "MEDIUM", "HARD"], "MEDIUM", always=False)
            comp = st.radio("Compound", ["SOFT", "MEDIUM", "HARD"], horizontal=True, key="sc_comp")
            d = deg[(deg.compound == comp) & deg.deg_s_per_lap.between(-0.2, 0.4)]
            order = d.groupby("team").deg_s_per_lap.median().sort_values().index
            tc = D.q("select team, any_value(team_color) c from raw.ff1_results where year = ? group by 1", (year,)).set_index("team").c.to_dict()
            fig = go.Figure()
            for t in order:
                s = d[d.team == t]
                fig.add_trace(go.Box(y=s.deg_s_per_lap, name=t, marker_color=tc.get(t, ui.MUTED), boxpoints="outliers"))
            fig.update_layout(title=f"Tire degradation on the {comp.lower()} tyre, every stint of {year} (lower is better)",
                              yaxis_title="Fuel-corrected seconds lost per lap of tire age", showlegend=False)
            ui.show(fig, 440, key="sc_deg")

if t4.open:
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

if t5.open:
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

if t6.open:
    with t6:
        rw = D.q("""select w.*, r.official_name, r.circuit_id from marts.race_weather w join staging.stg_races r using (race_key)
                    where w.year = ? order by w.round""", (year,))
        if rw.empty:
            ui.no_laps_note()
        else:
            st.markdown("""Conditions come from the official timing feed. A race counts as **wet** when at least 10% of its laps were run
on intermediates or full wets; a few drops on the sensor are not enough.""")
        fig = go.Figure()
        fig.add_trace(go.Bar(x=rw["round"], y=rw.track_temp_c, name="Track", marker_color=np.where(rw.wet_race, ui.TYRE["WET"], "#E10600"),
                             customdata=np.stack([rw.official_name, rw.air_temp_c.round(1), (rw.wet_tyre_share * 100).round(0)], axis=1),
                             hovertemplate="R%{x} %{customdata[0]}<br>track %{y:.1f}°C · air %{customdata[1]}°C<br>%{customdata[2]}% of laps on wet tires<extra></extra>"))
        fig.add_trace(go.Scatter(x=rw["round"], y=rw.air_temp_c, name="Air", mode="lines+markers", line=dict(color="#F4F4F6", width=2)))
        n_rounds = int(D.q("select max(round) n from staging.stg_races where year = ?", (year,)).n.iloc[0] or rw["round"].max())
        fig.update_layout(title=f"{year}: track and air temperature per race (blue bars: wet races)", yaxis_title="°C",
                          xaxis=dict(title="Round", dtick=1, range=[0.5, n_rounds + 0.5]),
                          legend=dict(orientation="h", y=-0.2))
        ui.show(fig, 380, key="wx_temps")

        ts = D.q("select * from marts.team_temperature_sensitivity where year = ? order by gap_change_per_10c", (year,))
        if ts.empty:
            st.info("Not enough dry races with lap data this season to measure temperature sensitivity (6 per team needed).")
        else:
            tc = D.q("select team, any_value(team_color) c from raw.ff1_results where year = ? group by 1", (year,)).set_index("team").c.to_dict()
            fig = go.Figure(go.Bar(y=ts.team, x=ts.gap_change_per_10c, orientation="h", marker_color=[tc.get(t, ui.MUTED) for t in ts.team],
                                   text=[f"{v:+.2f}" for v in ts.gap_change_per_10c], textposition="outside",
                                   customdata=np.stack([ts.races, ts.correlation.round(2), ts.min_track_c.round(0), ts.max_track_c.round(0)], axis=1),
                                   hovertemplate="%{y}: %{x:+.2f} pts of race-pace gap per +10°C<br>%{customdata[0]} dry races, %{customdata[2]}–%{customdata[3]}°C"
                                                 "<br>correlation %{customdata[1]}<extra></extra>"))
            fig.update_layout(title="Which cars like it hot? Change in race-pace gap per +10°C of track temperature",
                              xaxis_title="percentage points (negative = relatively faster when hot)", yaxis=dict(autorange="reversed"), showlegend=False)
            ui.show(fig, max(320, 32 * len(ts) + 100), key="wx_temp_sens")
            st.caption("Slope of each team's race-pace gap to the fastest car against track temperature, dry races only. "
                       "A dozen races is a small sample: read it as a tendency, not a law.")

        st.markdown("#### Rain masters (all seasons with lap data)")
        wp = D.q("select * from marts.driver_wet_performance where wet_races >= ? order by wet_edge desc", (3,))
        if wp.empty:
            st.info("Not enough wet races with lap data yet. This fills in as the archive back to 2018 loads.")
        else:
            top = wp.head(20).iloc[::-1]
            fig = go.Figure([
                go.Bar(y=top.driver_name, x=top.wet_beat_rate * 100, orientation="h", name="Wet", marker_color=ui.TYRE["WET"]),
                go.Bar(y=top.driver_name, x=top.dry_beat_rate * 100, orientation="h", name="Dry", marker_color=ui.MUTED)])
            fig.update_layout(title="How often a driver finishes ahead of his teammate: wet vs dry races", barmode="group",
                              xaxis=dict(title="% of races", range=[0, 100]), legend=dict(orientation="h", y=-0.12))
            ui.show(fig, max(420, 34 * len(top) + 100), key="wx_wet")
            st.dataframe(wp[["driver_name", "wet_races", "wet_beat_rate", "dry_beat_rate", "wet_edge", "wet_places_gained", "dry_places_gained"]]
                         .rename(columns={"driver_name": "Driver", "wet_races": "Wet races", "wet_beat_rate": "Beat teammate (wet)",
                                          "dry_beat_rate": "Beat teammate (dry)", "wet_edge": "Wet edge", "wet_places_gained": "Places gained (wet)",
                                          "dry_places_gained": "Places gained (dry)"}),
                         hide_index=True, width="stretch",
                         column_config={c: st.column_config.NumberColumn(format="percent") for c in ["Beat teammate (wet)", "Beat teammate (dry)", "Wet edge"]})
