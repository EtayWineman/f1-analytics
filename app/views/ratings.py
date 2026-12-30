"""Driver ratings, title odds and next-race forecast, with the methods explained."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from lib import data as D, links, ui

ui.page("Predictions", "Driver ratings, title odds, and how often the forecast is right", "ratings")
t1, t2, t3, t4 = links.tabs(["Driver ratings", "Title odds", "Next race forecast", "Forecast scorecard"], "rt_tab")

if t1.open:
    with t1:
        st.markdown("""**How it works.** A driver is only ever measured against the one rival with identical equipment: his teammate.
Every Grand Prix gives two results, who out-qualified whom and who finished ahead (mechanical retirements excluded).
Each result moves both ratings Elo-style (1500 start). Drivers who shared a teammate become comparable through him, which
links the whole grid and every era into one scale.""")
        r = D.q("select * from marts.driver_ratings where comparisons >= 40")
        years = D.seasons()
        c1, c2 = st.columns([1, 1])
        boards = ["Current grid", "All-time peak", "Active in a season"]
        links.choice("rt_view", "list", boards, always=False)
        view = c1.radio("Leaderboard", boards, horizontal=True, key="rt_view")
        if view == "Current grid":
            lb = r[r.last_season == years[0]].sort_values("rating", ascending=False)
            val, lab = "rating", "Rating now"
        elif view == "All-time peak":
            lb = r.sort_values("peak_rating", ascending=False).head(30)
            val, lab = "peak_rating", "Peak rating"
        else:
            links.choice("rt_year", "in", years, name=str, always=t1.open)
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

if t2.open:
    with t2:
        st.markdown("""**How it works.** After every round, the remaining races are simulated 4,000 times. Each driver's strength
comes from his points per race (65% the last eight rounds, 35% the season so far). Finishing orders are drawn from a
Plackett–Luce model, and each simulated season gets its own form swing per driver, for upgrades, slumps and luck.
Teams are simulated from their average weekend score and its spread. Available from 2014.""")
        yrs = D.q("select distinct year from marts.title_odds order by year desc").year.tolist()
        c1, c2 = st.columns(2)
        links.choice("to_year", "year", yrs, name=str, always=t2.open)
        links.choice("to_kind", "odds", ["driver", "constructor"], always=False)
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

if t3.open:
    with t3:
        fc = D.q("select * from marts.next_race_forecast order by pred_position")
        if fc.empty:
            st.info("No upcoming race on the calendar yet.")
        else:
            st.markdown(f"**{fc.race_slug.iloc[0].replace('-', ' ').title()} Grand Prix · {fc.race_date.iloc[0]:%d %B %Y}**")
            wt = D.q("select * from marts.forecast_weights").iloc[0]
            cl = D.q("select cluster_name from marts.circuit_profiles where circuit_id = ?", (fc.circuit_id.iloc[0],))
            ctype = cl.cluster_name.iloc[0] if not cl.empty else "this type"
            parts = [f"its median gap over the last six races ({wt.w_form:.0%})"]
            if wt.w_cluster > 0:
                parts.append(f"its gap at **{ctype}** tracks this season and last ({wt.w_cluster:.0%})")
            if wt.w_track > 0:
                parts.append(f"its record at this circuit over the last four seasons ({wt.w_track:.0%})")
            st.markdown(f"""**How it works.** Each team's expected qualifying gap to pole blends {", ".join(parts)}. Each driver then gets
half of his recent median gap to his teammate. The weights were chosen by testing every combination on {int(wt.train_from)}–{int(wt.train_to)};
history at the specific circuit did not improve the forecast once recent form and track type were in, so it gets {wt.w_track:.0%}.
Line-ups come from the published entry list, so driver moves are included; new regulations or upgrades are not.
See the **Forecast scorecard** tab for how accurate this has been.""")
        f = fc.iloc[::-1]
        fig = go.Figure(go.Bar(y=f.driver_name, x=f.pred_gap_pct, orientation="h", marker_color=f.color,
                               text=[f"P{p}  +{g:.2f}%" for p, g in zip(f.pred_position, f.pred_gap_pct)], textposition="outside",
                               customdata=np.stack([f.constructor_name, f.recent_gap.round(2), f.cluster_gap.round(2), f.tm_gap.round(3)], axis=1),
                               hovertemplate="%{y} · %{customdata[0]}<br>team recent %{customdata[1]}% · on this track type %{customdata[2]}%<br>vs teammate %{customdata[3]}%<extra></extra>"))
        fig.update_layout(title="Predicted gap to pole", xaxis_title="% of lap time", showlegend=False)
        ui.show(fig, max(460, 24 * len(f) + 80), key="fc_chart")

if t4.open:
    with t4:
        sc = D.q("select * from marts.forecast_scores")
        wt = D.q("select * from marts.forecast_weights").iloc[0]
        label = {"model": "The forecast", "form_only": "Recent form only", "last_race": "Repeat last race's order"}
        colr = {"model": "#E10600", "form_only": "#3671C6", "last_race": ui.MUTED}
        st.markdown(f"""**How it is tested.** For every Grand Prix since 2014 the forecast is rebuilt using only races before it, then compared with
the real qualifying result. It is measured against two simpler rules: *recent form only* (the same model without the track-type term) and
*repeat last race's order*. Weights were picked on {int(wt.train_from)}–{int(wt.train_to)}; the seasons after that are **out of sample**,
the honest test.""")
        links.flag("fs_oos", "unseen", True)
        oos = st.toggle(f"Out-of-sample seasons only ({int(wt.train_to) + 1} onward)", key="fs_oos")
        s = sc[sc.out_of_sample] if oos else sc
        agg = s.groupby("model").agg(rho=("spearman", "mean"), mae=("mae_positions", "mean"), pole=("pole_hit", "mean"),
                                     top3=("top3_hits", "mean"), races=("race_key", "nunique"))
        m, b = agg.loc["model"], agg.loc["last_race"]
        ui.kpis([(f"{m.rho:.2f}", f"Rank correlation with the real grid · baseline {b.rho:.2f}", "#E10600"),
                 (f"{m.mae:.1f}", f"Average places off per driver · baseline {b.mae:.1f}", None),
                 (f"{m.pole:.0%}", f"Pole-sitter called · baseline {b.pole:.0%}", None),
                 (f"{m.top3:.1f} / 3", f"Top-three drivers called · baseline {b.top3:.1f}", None),
                 (f"{int(m.races)}", "Races tested", None)], paint=False)
        st.write("")
        c1, c2 = st.columns([1.3, 1])
        with c1:
            by = s.groupby(["year", "model"]).spearman.mean().reset_index()
            fig = go.Figure()
            for k in ["model", "form_only", "last_race"]:
                g = by[by.model == k]
                fig.add_trace(go.Scatter(x=g.year, y=g.spearman, name=label[k], mode="lines+markers",
                                         line=dict(color=colr[k], width=3 if k == "model" else 2, dash="solid" if k == "model" else "dot")))
            if not oos:
                fig.add_vrect(x0=wt.train_from - 0.5, x1=wt.train_to + 0.5, fillcolor="#2E2E38", opacity=0.35, line_width=0,
                              annotation_text="weights tuned here", annotation_position="top left")
            fig.update_layout(title="Accuracy per season (rank correlation, 1 = perfect order)", yaxis=dict(range=[0, 1]),
                              hovermode="x unified", legend=dict(orientation="h", y=-0.18))
            ui.show(fig, 420, key="fs_season")
        with c2:
            st.markdown("**Reading it honestly**")
            diff = agg.loc["model", "rho"] - agg.loc["form_only", "rho"]
            per = s[s.model == "model"].groupby("year").spearman.mean()
            verdict = " — a small but real edge" if diff > 0.01 else " — within noise, so nearly all of the skill is recent form"
            st.markdown(f"""- The forecast beats simply repeating the last grid by **{agg.loc['model', 'rho'] - b.rho:+.2f}** in rank correlation
and calls the pole-sitter {m.pole:.0%} of the time against {b.pole:.0%}.
- Track type adds **{diff:+.3f}** over recent form alone{verdict}.
- History at the exact circuit was tested and dropped: it did not help once form and track type were known.
- Hardest season to call: **{int(per.idxmin())}** ({per.min():.2f}); easiest: **{int(per.idxmax())}** ({per.max():.2f}).""")
        yrs = sorted(s.year.unique(), reverse=True)
        c1, c2 = st.columns([1, 3])
        links.choice("fs_year", "test", yrs, name=str, always=t4.open)
        y = c1.selectbox("Season", yrs, key="fs_year")
        rr = D.q("""select b.round, r.official_name from marts.forecast_backtest b join staging.stg_races r using (race_key)
                where b.year = ? group by all order by round""", (y,))
        links.choice("fs_round", "round", rr["round"].tolist()[::-1], name=str, always=t4.open, parent=y)
        rd = c2.selectbox("Race", rr["round"].tolist()[::-1], format_func=lambda r: f"R{r} · {rr.set_index('round').loc[r, 'official_name']}", key="fs_round")
        det = D.q("""select b.*, d.abbreviation code, d.name, c.color from marts.forecast_backtest b
                 left join staging.stg_drivers d using (driver_id) left join staging.stg_constructors c using (constructor_id)
                 where b.year = ? and b.round = ?""", (y, rd))
        one = sc[(sc.year == y) & (sc["round"] == rd) & (sc.model == "model")]
        n = int(det.actual_position.max())
        fig = go.Figure(go.Scatter(x=det.pred_position, y=det.actual_position, mode="markers+text", text=det.code, textposition="middle right",
                                   marker=dict(size=12, color=det.color.fillna(ui.MUTED)), customdata=det.name,
                                   hovertemplate="%{customdata}: predicted P%{x}, qualified P%{y}<extra></extra>"))
        fig.add_trace(go.Scatter(x=[1, n], y=[1, n], mode="lines", line=dict(color=ui.MUTED, dash="dot"), hoverinfo="skip"))
        title = f"Predicted vs actual qualifying · rank correlation {one.spearman.iloc[0]:.2f}" if not one.empty else "Predicted vs actual qualifying"
        fig.update_layout(title=title, xaxis=dict(title="Predicted position", dtick=2), yaxis=dict(title="Qualified", autorange="reversed", dtick=2), showlegend=False)
        ui.show(fig, 480, key="fs_race")
