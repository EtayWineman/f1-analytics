"""About the project: architecture, sources, freshness and limitations."""
import streamlit as st

from lib import data as D, ui

ui.page("About", "How this app is built and kept current", "about")
m = D.meta()
ui.freshness(m)
st.markdown("### How the data flows")
st.markdown("""<div class="flow"><div><b>F1DB</b>Every result since 1950</div><div><b>OpenF1</b>Laps, tires, weather and telemetry since 2023</div><div><b>DuckDB and dbt</b>Cleaned, joined and tested tables</div>
<div><b>Python models</b>Ratings, title odds and forecasts</div><div><b>This app</b>Checks for new data every hour</div></div>""", unsafe_allow_html=True)
st.markdown("""
* **Ingestion.** `pipeline/ingest_f1db.py` reads every season since 1950 from [F1DB](https://github.com/f1db/f1db).
  Laps, tires, weather and fastest-lap telemetry come from [OpenF1](https://openf1.org) for 2023 onward. Each run loads only
  finished sessions it has not seen. With an F1 TV login, [FastF1](https://docs.fastf1.dev) can extend this back to 2018.
* **Transformation.** A dbt project (`dbt/`) builds typed staging views and the marts every page reads, with data tests
  (uniqueness, accepted values, champion has the most points, and known facts).
* **Models.** `pipeline/analytics.py`: teammate Elo ratings, the Monte Carlo championship simulator, circuit types
  (k-means), the next-race forecast and its walk-forward backtest.
* **Automation.** A GitHub Actions workflow runs every few hours, rebuilds the warehouse and
  publishes it as the `data-latest` release asset. This app downloads that file and checks for a new one every hour.

### Definitions
* **Mechanical retirement:** any DNF except collisions, accidents, spins, punctures, illness and disqualifications.
* **Qualifying gap:** time in the deepest session both cars (or the team's best car and pole) reached; gaps over 3%
  (rain, red flags) are excluded from medians.
* **Pit-lane time:** compared with each race's median, so circuits with long pit lanes don't distort team rankings.
* **Clean lap:** a timed green-flag lap that is not lap 1, not an in- or out-lap and not deleted.
* **Tire degradation:** slope of lap time against tire age within a stint, after adding back about 0.03 s per lap of fuel burn.
* **Practice long run:** 5+ laps on one set of tires in FP1–FP3, excluding push laps (within 2% of the session best),
  cool-down laps and laps over 1.5 s off the run's median.
* **3D Lab:** each driver's fastest lap of the session, pinned to the official lap and sector times. Gaps between the sector lines are
  estimates (compared with the speed trace, they agree to about a tenth of a second per section). The 3D car is a generic 2026-size model, not any team's design.
* **Wet race:** at least 10% of race laps run on intermediate or full wet tires.
* **Track type:** k-means groups of circuits by pole speed relative to that season's calendar, corners per km and
  street/permanent, using each circuit's last eight Grands Prix.

### Limitations
Lap, tire and telemetry data start in 2023. Early championships counted only some results and had shared drives;
career totals use championship points as officially awarded. Ratings compare drivers with teammates, so a driver who only
ever had one teammate is less certain. Predictions ignore new regulations, upgrades and weather. Practice fuel loads are unknown, so long-run pace is an indicator only.
""")
