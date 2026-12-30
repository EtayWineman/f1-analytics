"""Circuits: every track grouped by type, how each team performs on each type, and a profile per circuit."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, links, ui

TYPE_COLORS = {"High-speed permanent": "#E10600", "Medium-speed permanent": "#3671C6", "Fast & low-drag": "#FFC906",
               "Street": "#27F4D2", "Tight street": "#B57EDC"}

ui.page("Circuits", "Track types, and which cars they suit", "circuits")
cp = D.q("select * from marts.circuit_profiles order by last_year desc, grands_prix desc")
cp["color"] = cp.cluster_name.map(TYPE_COLORS).fillna(ui.MUTED)
years = D.seasons()

t1, t2, t3 = links.tabs(["Track types", "Car vs track type", "Circuit profile"], "ci_tab")

if t1.open:
    with t1:
        st.markdown("""**How it works.** Every circuit is described by how fast a pole lap is compared with the rest of that season's
calendar (so eras compare fairly), corners per kilometer, and whether it is a street circuit. Each value is the median of the
circuit's last eight Grands Prix, so the current layout dominates. Circuits used since 2000 are grouped with k-means;
older circuits join the nearest group.""")
        scopes = ["On the calendar since 2020", "Used since 2000", "All since 1950"]
        links.choice("ci_scope", "show", scopes, always=False)
        scope = st.radio("Circuits", scopes, horizontal=True, key="ci_scope")
        first = {"On the calendar since 2020": 2020, "Used since 2000": 2000, "All since 1950": 0}[scope]
        s = cp[cp.last_year >= first]
        c1, c2 = st.columns([1.15, 1])
        with c1:
            fig = go.Figure()
            for name, g in s.groupby("cluster_name"):
                # label only the circuits that stand apart; the crowded middle is readable on hover
                far = ((g.speed_index - 1).abs() > 0.12) | ((g.turns_per_km - s.turns_per_km.median()).abs() > 0.8)
                fig.add_trace(go.Scatter(x=g.turns_per_km, y=g.speed_index * 100, mode="markers+text", name=name,
                                         text=np.where(far, g.name, ""), hovertext=g.name,
                                         textposition="top center", textfont=dict(size=10),
                                         marker=dict(size=np.clip(g.grands_prix, 4, 70) ** 0.5 * 3 + 4, color=TYPE_COLORS.get(name, ui.MUTED),
                                                     line=dict(width=1, color="#15151E")),
                                         customdata=np.stack([g.pole_kmh_last.round(0), g.grands_prix, g.length_km], axis=1),
                                         hovertemplate="%{hovertext}<br>pole speed %{y:.0f}% of season median (%{customdata[0]} km/h)"
                                                       "<br>%{x:.1f} corners/km · %{customdata[2]} km · %{customdata[1]} GPs<extra></extra>"))
            fig.add_hline(y=100, line=dict(color=ui.MUTED, dash="dot", width=1))
            fig.update_layout(title="Speed vs corners (bubble size: Grands Prix held)", xaxis_title="Corners per km",
                              yaxis_title="Pole lap speed, % of season median", legend=dict(orientation="h", y=-0.2))
            ui.show(fig, 560, key="ci_scatter")
        with c2:
            fig = go.Figure()
            for name, g in s.groupby("cluster_name"):
                fig.add_trace(go.Scattergeo(lon=g.lon, lat=g.lat, text=g.name + " · " + g.country, mode="markers", name=name,
                                            marker=dict(size=9, color=TYPE_COLORS.get(name, ui.MUTED), line=dict(width=1, color="#15151E")),
                                            hovertemplate="%{text}<extra></extra>", showlegend=False))
            fig.update_geos(projection_type="natural earth", showcountries=True, countrycolor="#2E2E38", showcoastlines=False,
                            landcolor="#1F1F27", bgcolor="rgba(0,0,0,0)", showocean=False, showframe=False)
            fig.update_layout(title="Where they are", margin=dict(l=0, r=0, t=40, b=0))
            ui.show(fig, 560, key="ci_map")
        summary = s.groupby("cluster_name").agg(circuits=("name", "count"), speed=("speed_index", "mean"), corners=("turns_per_km", "mean"),
                                                examples=("name", lambda x: ", ".join(x.head(6)))).reset_index()
        summary["speed"] = (summary.speed * 100).round(0).astype(int).astype(str) + "%"
        summary["corners"] = summary.corners.round(1)
        st.dataframe(summary.rename(columns={"cluster_name": "Type", "circuits": "Circuits", "speed": "Pole speed vs median",
                                             "corners": "Corners/km", "examples": "Most recent"}), hide_index=True, width="stretch")

if t2.open:
    with t2:
        links.choice("ci_year", "year", years, name=str, always=t2.open)
        year = st.selectbox("Season", years, key="ci_year")
        g = D.q("""select q.constructor_id, q.constructor_name, q.color, p.cluster_name, median(q.gap_to_pole_pct) as gap, count(*) as races
                   from marts.quali_gap_by_race q join staging.stg_races r using (race_key) join marts.circuit_profiles p using (circuit_id)
                   where q.year = ? and q.gap_to_pole_pct < 3 group by all""", (year,))
        if g.empty:
            st.info("No qualifying data for this season.")
        else:
            st.markdown("Median qualifying gap to pole of each team's best car, by track type. Read across a row to see where a car "
                        "is strongest; the cell color is the gap relative to the team's own season average (blue = better there).")
            piv = g.pivot_table(index="constructor_name", columns="cluster_name", values="gap")
            piv = piv.loc[piv.mean(axis=1).sort_values().index]
            rel = piv.sub(piv.mean(axis=1), axis=0)
            n = g.pivot_table(index="constructor_name", columns="cluster_name", values="races").reindex_like(piv)
            text = [[("" if np.isnan(v) else f"{v:.2f}%<br><sub>{int(k)} GP</sub>") for v, k in zip(r1, r2)] for r1, r2 in zip(piv.values, n.fillna(0).values)]
            fig = go.Figure(go.Heatmap(z=rel.values, x=piv.columns, y=piv.index, text=text, texttemplate="%{text}",
                                       colorscale=[[0, "#3671C6"], [0.5, "#1F1F27"], [1, "#E10600"]], zmid=0,
                                       colorbar=dict(title="vs own avg"), hovertemplate="%{y} · %{x}<br>relative %{z:+.2f} pts<extra></extra>"))
            fig.update_layout(title=f"{year}: where each car is strongest", yaxis=dict(autorange="reversed"), xaxis=dict(side="bottom"))
            ui.show(fig, max(360, 42 * len(piv) + 120), key="ci_heat")

if t3.open:
    with t3:
        cur = cp[cp.last_year >= 2000]
        cids = cur.circuit_id.tolist() + cp[cp.last_year < 2000].circuit_id.tolist()
        links.choice("ci_one", "circuit", cids, name=str, always=t3.open)
        cid = st.selectbox("Circuit", cids,
                           format_func=lambda c: f"{cp.set_index('circuit_id').loc[c, 'name']} ({cp.set_index('circuit_id').loc[c, 'country']})", key="ci_one")
        c = cp.set_index("circuit_id").loc[cid]
        items = [(c.cluster_name, "Track type", c.color), (f"{int(c.grands_prix)}", f"Grands Prix · {int(c.first_year)}–{int(c.last_year)}", None),
                 (f"{c.length_km:.3f} km", f"{int(c.turns) if c.turns == c.turns else '–'} corners", None),
                 (f"{c.pole_kmh_last:.0f} km/h", "Latest pole, average speed", None)]
        if c.full_throttle_pct == c.full_throttle_pct:
            items.append((f"{c.full_throttle_pct:.0f}%", f"Full throttle · top {c.top_speed_kmh:.0f} km/h", None))
        ui.kpis(items, paint=False)
        st.write("")
        w = D.q("""select driver_name, constructor_name, constructor_color, count(*) filter (where is_win) wins, count(*) filter (where is_pole) poles,
                          count(*) filter (where is_podium) podiums, max(year) filter (where is_win) last_win
                   from marts.fct_results where circuit_id = ? and session = 'R' group by 1, 2, 3""", (cid,))
        c1, c2 = st.columns(2)
        with c1:
            d = w.groupby("driver_name").agg(wins=("wins", "sum"), poles=("poles", "sum"), podiums=("podiums", "sum")).query("wins > 0") \
                 .sort_values(["wins", "podiums"], ascending=False).head(12).iloc[::-1]
            fig = go.Figure([go.Bar(y=d.index, x=d.wins, orientation="h", name="Wins", marker_color="#E10600", text=d.wins, textposition="outside"),
                             go.Bar(y=d.index, x=d.poles, orientation="h", name="Poles", marker_color=ui.MUTED)])
            fig.update_layout(title="Most successful drivers here", barmode="group", legend=dict(orientation="h", y=-0.15))
            ui.show(fig, 440, key="ci_drv")
        with c2:
            t = w.groupby(["constructor_name"]).agg(wins=("wins", "sum"), color=("constructor_color", "first")).query("wins > 0") \
                 .sort_values("wins", ascending=False).head(10).iloc[::-1]
            fig = go.Figure(go.Bar(y=t.index, x=t.wins, orientation="h", marker_color=t.color.fillna(ui.MUTED), text=t.wins, textposition="outside"))
            fig.update_layout(title="Most successful teams here", showlegend=False)
            ui.show(fig, 440, key="ci_team")
        ev = D.q("""select r.year, r.course_length_km * 3600 / q.best_s as pole_kmh, d.name as pole_driver, f.driver_name as winner
                    from staging.stg_races r join staging.stg_qualifying q on q.race_key = r.race_key and q.position = 1
                    left join staging.stg_drivers d on d.driver_id = q.driver_id
                    left join marts.fct_results f on f.race_key = r.race_key and f.session = 'R' and f.is_win
                    where r.circuit_id = ? order by r.year""", (cid,))
        if len(ev) > 1:
            fig = go.Figure(go.Scatter(x=ev.year, y=ev.pole_kmh, mode="lines+markers", line=dict(color=c.color, width=2.5),
                                       customdata=np.stack([ev.pole_driver.fillna("–"), ev.winner.fillna("–")], axis=1),
                                       hovertemplate="%{x}: %{y:.1f} km/h<br>pole %{customdata[0]} · won by %{customdata[1]}<extra></extra>"))
            fig.update_layout(title="Pole lap average speed over the years (layout changes show as jumps)", yaxis_title="km/h")
            ui.show(fig, 360, key="ci_speed")
