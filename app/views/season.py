"""Season overview: champions, standings race, title odds, latest race, next race forecast."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, links, ui

ui.page("Season", "The championship race, round by round", "season")
meta = D.meta()
ui.freshness(meta)

years = D.seasons()
links.choice("season_year", "year", years, name=str)
year = st.selectbox("Season", years, key="season_year")

ds = D.q("select * from marts.driver_season where year = ? order by coalesce(championship_position, 999), championship_points desc", (year,))
cs = D.q("select * from marts.constructor_season where year = ? order by coalesce(championship_position, 999), championship_points desc", (year,))
races = D.q("select count(distinct race_key) n from marts.fct_results where year = ? and session='R'", (year,)).n.iloc[0]
planned = D.q("select count(*) n from staging.stg_races where year = ?", (year,)).n.iloc[0]

if ds.empty:
    st.warning("No results for this season yet.")
    st.stop()
lead, team = ds.iloc[0], cs.iloc[0]
done = races >= planned
ui.kpis([
    (lead.driver_name, ("Champion" if done else "Leader") + f" · {lead.championship_points:g} pts", lead.team_color),
    (team.constructor_name, ("Constructors' champion" if done else "Leading team") + f" · {team.championship_points:g} pts", team.color),
    (f"{races}/{planned}", "Races run", None),
    (str(int(ds.wins.max())), f"Most wins · {ds.loc[ds.wins.idxmax(), 'driver_name']}", ds.loc[ds.wins.idxmax(), "team_color"]),
    (str(int(ds.poles.max())), f"Most poles · {ds.loc[ds.poles.idxmax(), 'driver_name']}", ds.loc[ds.poles.idxmax(), "team_color"]),
])
st.write("")

ui.title(f"{year} season")
tab_d, tab_c = links.tabs(["Drivers' championship", "Constructors' championship"], "season_tab")
for tab, kind, top in [(tab_d, "driver", 10), (tab_c, "constructor", 10)]:
    if tab.open:
        with tab:
            sp = D.q("select * from marts.standings_progress where year = ? and kind = ? order by round", (year, kind))
            if sp.empty:
                st.info("No standings for this season.")
                continue
            final = sp[sp["round"] == sp["round"].max()].sort_values("position")
            leaders = final.entity_id.head(top).tolist()
            c1, c2 = st.columns([2.2, 1])
            with c1:
                fig = go.Figure()
                seen = {}
                for e in reversed(leaders):
                    s = sp[sp.entity_id == e]
                    col = s.color.iloc[0] or ui.MUTED
                    dash = "dot" if seen.get(col) else "solid"
                    seen[col] = True
                    fig.add_trace(go.Scatter(x=s["round"], y=s.points, name=s.name.iloc[0], mode="lines",
                                             line=dict(color=col, width=3 if e == leaders[0] else 2, dash=dash),
                                             customdata=s.race_slug, hovertemplate="%{fullData.name}<br>R%{x} %{customdata}: %{y:g} pts<extra></extra>"))
                fig.update_layout(title="Points after each round", xaxis_title="Round", yaxis_title="Points", hovermode="x unified",
                                  legend=dict(orientation="v", x=1.01, y=1))
                ui.show(fig, 440, key=f"prog_{kind}")
            with c2:
                tbl = final[["position", "name", "points"]].head(20).rename(columns={"position": "Pos", "name": "Name", "points": "Pts"})
                st.dataframe(tbl, hide_index=True, width="stretch", height=440)

odds = D.q("select o.*, coalesce(d.name, c.name) as name, coalesce(dc.color, c.color) as color from marts.title_odds o "
           "left join staging.stg_drivers d on o.kind='driver' and d.driver_id=o.entity_id "
           "left join marts.driver_season ds on o.kind='driver' and ds.driver_id=o.entity_id and ds.year=o.year "
           "left join staging.stg_constructors dc on dc.constructor_id = ds.last_constructor_id "
           "left join staging.stg_constructors c on o.kind='constructor' and c.constructor_id=o.entity_id "
           "where o.year = ? order by round", (year,))
if not odds.empty:
    st.subheader("How the title race unfolded")
    st.caption("Chance of winning the championship after each round, from 4,000 simulated finishes of the remaining races (see Predictions for the method).")
    links.choice("odds_kind", "odds", ["driver", "constructor"], always=False)
    kind = st.radio("Championship", ["driver", "constructor"], horizontal=True, format_func=lambda k: "Drivers" if k == "driver" else "Constructors", key="odds_kind")
    o = odds[odds.kind == kind]
    keep = o.groupby("entity_id").p_title.max().loc[lambda s: s >= 0.03].index
    fig = go.Figure()
    for e in keep:
        s = o[o.entity_id == e]
        fig.add_trace(go.Scatter(x=s["round"], y=s.p_title * 100, name=s.name.iloc[0], mode="lines+markers",
                                 line=dict(color=s.color.iloc[0], width=2.5), marker=dict(size=5),
                                 hovertemplate="%{fullData.name}: %{y:.0f}% after R%{x}<extra></extra>"))
    fig.update_layout(yaxis=dict(title="Title chance (%)", range=[0, 102]), xaxis_title="After round", hovermode="x unified")
    ui.show(fig, 360, key="odds")

st.subheader("Latest race")
last = D.q("select race_key, round, official_name, race_date from marts.fct_results where year = ? and session='R' order by race_key desc limit 1", (year,))
if not last.empty:
    rk = int(last.race_key.iloc[0])
    res = D.q("select position, driver_name, constructor_name, constructor_color, grid, points, reason_retired, race_time_s "
              "from marts.fct_results where race_key = ? and session='R' order by position nulls last, laps desc", (rk,))
    st.markdown(f"**{last.official_name.iloc[0]}** · {last.race_date.iloc[0]:%B %d, %Y}")
    pod = res.head(3)
    ui.kpis([(r.driver_name, f"{place} · {r.constructor_name} · from P{int(r.grid)}" if pd.notna(r.grid) else f"{place} · {r.constructor_name}", r.constructor_color)
             for (_, r), place in zip(pod.iterrows(), ["Winner", "Second", "Third"])], paint=False)
    with st.expander("Full classification"):
        st.dataframe(res.drop(columns=["constructor_color", "race_time_s"]).rename(columns=str.title), hide_index=True, width="stretch")
    st.page_link("views/race.py", label="Open this race in Races", query_params={"year": str(year), "round": str(int(last["round"].iloc[0]))})

fc = D.q("select * from marts.next_race_forecast order by pred_position") if year == years[0] else None
if fc is not None and not fc.empty:
    st.subheader(f"Next up: {fc.race_slug.iloc[0].replace('-', ' ').title()} GP · {fc.race_date.iloc[0]:%d %b %Y}")
    st.caption("Forecast qualifying order from recent team pace, this track's history and each driver's gap to his teammate.")
    f = fc.head(10).iloc[::-1]
    fig = go.Figure(go.Bar(x=f.pred_gap_pct, y=f.driver_name + "  ", orientation="h", marker_color=f.color,
                           text=[f"+{g:.2f}%" if g else "pole" for g in f.pred_gap_pct], textposition="outside",
                           customdata=f.constructor_name, hovertemplate="%{y}%{customdata}<br>+%{x:.2f}% to pole<extra></extra>"))
    fig.update_layout(xaxis_title="Predicted gap to pole (%)", showlegend=False)
    ui.show(fig, 380, key="forecast")
