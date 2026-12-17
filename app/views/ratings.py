"""Driver ratings, title odds and next-race forecast, with the methods explained."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, ui

ui.page("Ratings & predictions", "Teammate Elo · championship simulator · next-race forecast")
t1, t2, t3 = st.tabs(["Driver ratings", "Title odds", "Next race forecast"])

with t1:
    st.markdown("""**How it works.** A driver is only ever measured against the one rival with identical equipment: his teammate.
Every Grand Prix gives two results, who out-qualified whom and who finished ahead (mechanical retirements excluded).
Each result moves both ratings Elo-style (1500 start). Drivers who shared a teammate become comparable through him, which
links the whole grid and every era into one scale.""")
    r = D.q("select * from marts.driver_ratings where comparisons >= 40")
    years = D.seasons()
    c1, c2 = st.columns([1, 1])
    view = c1.radio("Leaderboard", ["Current grid", "All-time peak", "Active in a season"], horizontal=True, key="rt_view")
    if view == "Current grid":
        lb = r[r.last_season == years[0]].sort_values("rating", ascending=False)
        val, lab = "rating", "Rating now"
    elif view == "All-time peak":
        lb = r.sort_values("peak_rating", ascending=False).head(30)
        val, lab = "peak_rating", "Peak rating"
    else:
        y = c2.selectbox("Season", years, key="rt_year")
        ids = D.q("select distinct driver_id from marts.driver_season where year = ?", (y,)).driver_id
        hist = D.q("select driver_id, arg_max(rating, race_key) as rating_then from marts.driver_rating_history where year = ? group by 1", (y,))
        lb = r[r.driver_id.isin(ids)].merge(hist, on="driver_id").sort_values("rating_then", ascending=False)
        val, lab = "rating_then", f"Rating at end of {y}"
    lb = lb.head(25).iloc[::-1]
    fig = go.Figure(go.Bar(y=lb.driver_name, x=lb[val], orientation="h", marker_color=lb.team_color.fillna(ui.MUTED),
                           text=lb[val].round(0).astype(int), textposition="outside",
                           customdata=np.stack([lb.peak_year, lb.comparisons], axis=1),
                           hovertemplate="%{y}: %{x:.0f}<br>peak in %{customdata[0]} · %{customdata[1]} teammate comparisons<extra></extra>"))
    fig.update_layout(title=lab, xaxis=dict(range=[1300, max(2100, float(lb[val].max()) + 60)]), showlegend=False)
    ui.show(fig, max(420, 24 * len(lb) + 80), key="rt_lb")
    st.caption("Drivers with at least 40 teammate comparisons. Ratings measure performance relative to teammates, not car speed.")

with t2:
    st.markdown("""**How it works.** After every round, the remaining races are simulated 4,000 times. Each driver's strength
comes from his points per race (65% the last eight rounds, 35% the season so far). Finishing orders are drawn from a
Plackett–Luce model, and each simulated season gets its own form swing per driver, for upgrades, slumps and luck.
Teams are simulated from their average weekend score and its spread. Available from 2014.""")
    yrs = D.q("select distinct year from marts.title_odds order by year desc").year.tolist()
    c1, c2 = st.columns(2)
    y = c1.selectbox("Season", yrs, key="to_year")
    kind = c2.radio("Championship", ["driver", "constructor"], horizontal=True, format_func=lambda k: "Drivers" if k == "driver" else "Constructors", key="to_kind")
    o = D.q("select o.*, coalesce(d.name, c.name) as name, coalesce(dc.color, c.color) as color from marts.title_odds o "
            "left join staging.stg_drivers d on o.kind='driver' and d.driver_id=o.entity_id "
            "left join marts.driver_season ds on o.kind='driver' and ds.driver_id=o.entity_id and ds.year=o.year "
            "left join staging.stg_constructors dc on dc.constructor_id = ds.last_constructor_id "
            "left join staging.stg_constructors c on o.kind='constructor' and c.constructor_id=o.entity_id "
            "where o.year = ? and o.kind = ? order by round", (y, kind))
    keep = o.groupby("entity_id").p_title.max().loc[lambda s: s >= 0.02].index
    fig = go.Figure()
    seen = {}
    for e in keep:
        s = o[o.entity_id == e]
        col = s.color.iloc[0]
        dash = "dot" if seen.get(col) else "solid"; seen[col] = True
        fig.add_trace(go.Scatter(x=s["round"], y=s.p_title * 100, name=s.name.iloc[0], mode="lines+markers", line=dict(color=col, width=2.5, dash=dash),
                                 customdata=np.stack([s.points, s.races_left], axis=1),
                                 hovertemplate="%{fullData.name}: %{y:.1f}%<br>%{customdata[0]:g} pts · %{customdata[1]} races left<extra></extra>"))
    fig.update_layout(title=f"{y}: chance of the title after each round", yaxis=dict(title="%", range=[0, 102]), xaxis_title="After round", hovermode="x unified")
    ui.show(fig, 440, key="to_chart")
    closest = D.q("""select year, max(p_title) filter (where races_left = 1) as top_before_finale from marts.title_odds
                     where kind = 'driver' group by 1 having top_before_finale is not null order by top_before_finale limit 5""")
    if not closest.empty:
        st.caption("Closest title deciders since 2014 (leader's chance before the final race): " +
                   ", ".join(f"{int(r.year)} ({r.top_before_finale * 100:.0f}%)" for r in closest.itertuples()))

with t3:
    fc = D.q("select * from marts.next_race_forecast order by pred_position")
    if fc.empty:
        st.info("No upcoming race on the calendar yet.")
    else:
        st.markdown(f"**{fc.race_slug.iloc[0].replace('-', ' ').title()} Grand Prix · {fc.race_date.iloc[0]:%d %B %Y}**")
        st.markdown("""**How it works.** Each team's expected qualifying gap to pole blends its median gap over the last six races (70%)
with its record at this circuit over the last four seasons (30%). Each driver then gets half of his recent median gap to his
teammate. Line-ups come from the published entry list, so driver moves are included; new regulations or upgrades are not.""")
        f = fc.iloc[::-1]
        fig = go.Figure(go.Bar(y=f.driver_name, x=f.pred_gap_pct, orientation="h", marker_color=f.color,
                               text=[f"P{p}  +{g:.2f}%" for p, g in zip(f.pred_position, f.pred_gap_pct)], textposition="outside",
                               customdata=np.stack([f.constructor_name, f.recent_gap.round(2), f.track_gap.round(2), f.tm_gap.round(3)], axis=1),
                               hovertemplate="%{y} · %{customdata[0]}<br>team recent %{customdata[1]}% · at this track %{customdata[2]}%<br>vs teammate %{customdata[3]}%<extra></extra>"))
        fig.update_layout(title="Predicted gap to pole", xaxis_title="% of lap time", showlegend=False)
        ui.show(fig, max(460, 24 * len(f) + 80), key="fc_chart")
