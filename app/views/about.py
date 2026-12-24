"""About the project: architecture, sources, freshness and limitations."""
import streamlit as st

from lib import data as D, ui

ui.page("About & data", "How this app is built and kept current")
m = D.meta()
ui.freshness(m)
st.markdown("""
### Pipeline

```
F1DB (git, YAML)  ─┐                      ┌─ dbt: staging → marts (+ tests) ─┐
                   ├─► Parquet lake ─► DuckDB raw ─┤                                    ├─► f1.duckdb ─► GitHub release ─► this app
FastF1 (2018+)    ─┘                      └─ Python models: ratings, title odds, forecast ┘
```

* **Ingestion.** `pipeline/ingest_f1db.py` reads every season since 1950 from [F1DB](https://github.com/f1db/f1db).
  `pipeline/ingest_fastf1.py` loads laps, tyres, weather and fastest-lap telemetry from [FastF1](https://docs.fastf1.dev)
  for 2018 onwards, incrementally: each run loads only finished sessions it has not seen.
* **Transformation.** A dbt project (`dbt/`) builds typed staging views and the marts every page reads, with data tests
  (uniqueness, accepted values, champion has the most points, and known facts).
* **Models.** `pipeline/analytics.py`: teammate Elo ratings, the Monte Carlo championship simulator, circuit types
  (k-means), the next-race forecast and its walk-forward backtest.
* **Automation.** A GitHub Actions workflow runs after every race weekend (and on demand), rebuilds the warehouse and
  publishes it as the `data-latest` release asset. This app downloads that file and checks for a new one every hour.

### Definitions
* **Mechanical retirement:** any DNF except collisions, accidents, spins, punctures, illness and disqualifications.
* **Qualifying gap:** time in the deepest session both cars (or the team's best car and pole) reached; gaps over 3%
  (rain, red flags) are excluded from medians.
* **Pit-lane time:** compared with each race's median, so circuits with long pit lanes don't distort team rankings.
* **Clean lap:** a timed green-flag lap that is not lap 1, not an in- or out-lap and not deleted.
* **Tyre degradation:** slope of lap time against tyre age within a stint, after adding back about 0.03 s per lap of fuel burn.
* **Practice long run:** 5+ laps on one set of tyres in FP1–FP3, excluding push laps (within 2% of the session best),
  cool-down laps and laps over 1.5 s off the run's median.
* **3D Lab:** each driver's fastest lap of the session, pinned to the official lap and sector times. Gaps between the sector lines are
  estimates (compared with the speed trace, they agree to about a tenth of a second per section). The 3D car is a generic 2026-size model, not any team's design.
* **Wet race:** at least 10% of race laps run on intermediate or full wet tyres.
* **Track type:** k-means groups of circuits by pole speed relative to that season's calendar, corners per km and
  street/permanent, using each circuit's last eight Grands Prix.

### Limitations
Lap, tyre and telemetry data exist only from 2018. Early championships counted only some results and had shared drives;
career totals use championship points as officially awarded. Ratings compare drivers with teammates, so a driver who only
ever had one teammate is less certain. Predictions ignore new regulations, upgrades and weather. Practice fuel loads are unknown, so long-run pace is an indicator only.
""")
