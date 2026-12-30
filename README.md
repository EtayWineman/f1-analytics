# F1 Analytics

Every Formula 1 season since 1950 in one app, updated automatically after each session. You can look up any driver or team, put up to four of them side by side, take apart any race weekend down to the telemetry, and follow live title odds and next-race forecasts.

**Stack:** Python end to end. F1DB + FastF1/OpenF1 → Parquet lake → DuckDB → dbt → Streamlit + Plotly, refreshed by GitHub Actions.

![CI](https://github.com/EtayWineman/f1-analytics/actions/workflows/ci.yml/badge.svg)
![Refresh data](https://github.com/EtayWineman/f1-analytics/actions/workflows/refresh.yml/badge.svg)

## What's in the app

| Page | What it answers |
|---|---|
| **Home** | The championship leader's car live in 3D, the next race with its forecast, and the season drawn as circuit outlines |
| **Season** | Standings and how they moved through the year, title odds, the latest podium, next-race forecast |
| **Drivers** | Career, teammate head-to-heads, season detail and rating history; **compare** 2–4 drivers, aligned by season or by career year |
| **Teams** | History, season detail, reliability and pit crew, driver line-ups; **compare** teams across any span of seasons |
| **Race explorer** | Any race since 1950: results, qualifying, lap chart and gaps, stints and race pace, tyre degradation, telemetry (track map of who was faster where, speed trace with braking zones, running delta, throttle), and practice long runs next to real race pace |
| **3D Lab** | Real telemetry replayed in 3D: a detailed car you can x-ray and take apart, with 18 explained parts, one lap between any two drivers with chase, onboard and helicopter cameras and a guided walk-through of where the time is won, the whole grid running at once, and full race replays from 2023: every car, lap, stop, pass and flag |
| **Circuits** | Every circuit grouped into track types, which car is strongest on which type in any season, and a profile per circuit |
| **Predictions** | Teammate-based Elo ratings across all eras, Monte Carlo title odds round by round, next-race qualifying forecast, and a scorecard of how accurate that forecast has been |
| **Strategy & car performance** | Car development through a season, speed profile, tyre degradation, pit crews, engine reliability, weather (which cars like heat, who is strongest in the wet) |

Lap-level data (laps, stints, practice long runs, telemetry, weather) comes from the official timing feed. Everything else goes back to 1950.

### Lap data: FastF1 or OpenF1

Since October 2026, Formula 1's live-timing archive, which FastF1 reads, needs an **F1 TV Access** login. The pipeline handles both cases:

| | Coverage | Needs |
|---|---|---|
| **FastF1** | 2018 onwards | Repository secrets `F1_USERNAME` and `F1_PASSWORD` (an F1 TV Access account or higher) |
| **OpenF1** (default without the secrets) | 2023 onwards | Nothing; free for historical data, 30 requests/minute |

Both write the same tables, so the app does not care which one ran. If you add the secrets later, the next runs backfill 2018–2022 with FastF1 and skip what OpenF1 already loaded.

## Architecture

```
F1DB (git, YAML) ──┐                        ┌─ staging (views) ─┐
                   ├─► data/lake/*.parquet ─► DuckDB raw schema ─► dbt ─► marts (tables) ─► pipeline/analytics.py ─► Streamlit
FastF1 (live timing)┘   incremental per session                   models + data tests       ratings · title odds · forecast
```

* **Ingest.** `pipeline/ingest_openf1.py` is the OpenF1 equivalent of the FastF1 ingester: it rebuilds per-lap track status from race-control messages, race positions from lap end times, and telemetry distance by integrating speed. `pipeline/ingest_f1db.py` clones [F1DB](https://github.com/f1db/f1db) and flattens it into 34 Parquet tables. `pipeline/ingest_fastf1.py` is incremental: a manifest records every session already loaded, so each run fetches only new sessions (newest first, with a session and time budget). It writes laps, results, weather and each driver's fastest lap resampled to a 10 m grid (qualifying and race), plus practice laps for long-run analysis.
* **Warehouse.** `pipeline/load_warehouse.py` rebuilds `data/f1.duckdb` from the lake on every run, so builds are deterministic.
* **Transform.** dbt models in `dbt/models`: staging cleans and types the sources; marts hold teammate head-to-heads, career and season aggregates, quali gaps, race pace, fuel-corrected stint degradation, pit-crew deltas and reliability by engine. Data tests guard keys and invariants (for example, the champion always has the most points), and dbt unit tests pin the trickier logic (long-run detection, the wet-race rule) to hand-made inputs.
* **Models.** `pipeline/analytics.py` writes:
  * **Driver ratings.** Elo computed only from teammate comparisons (qualifying and race), because a teammate is the one rival with the same car. Mechanical retirements are excluded. Shared teammates chain every era onto one scale.
  * **Title odds.** Plackett–Luce Monte Carlo over the remaining rounds (4,000 seasons), using recent form shrunk towards the field. Recomputed after every round since 2014.
  * **Circuit types.** k-means on pole speed (relative to that season's calendar), corners per km and street/permanent. Five groups: high-speed permanent, medium-speed permanent, fast & low-drag, street, tight street.
  * **Next-race forecast.** Each team's expected qualifying gap from its recent form and its form on the same track type, then split between its two drivers by their head-to-head. The weights are chosen by grid search on 2014–2021.
  * **Forecast backtest.** Every Grand Prix since 2014 is re-forecast using only earlier races and scored against the real grid (rank correlation, places off, pole and top-three hits), next to two baselines. Seasons from 2022 onward are out of sample. So far the forecast clearly beats "repeat the last grid", and track type adds only a little over recent form; history at the exact circuit did not help and was dropped.
* **3D Lab.** `app/lib/lab.py` resamples every driver's fastest lap to a common grid, pins it to the official sector times (feed start times are approximate) and drops laps where the feed lost samples. `app/components/lab3d` is a small three.js front end; the car is modeled in code, with no model files. The built files in `dist/` are committed, so the app needs no Node. To change it: `cd app/components/lab3d && npm ci && npm run build`.
* **Race replay.** `app/lib/race3d.py` needs no position data: the times at which each car crossed the two sector lines and the finish are enough (about 45 KB per race). The page moves cars between those lines at the pace of a reference lap, so positions are exact at the lines and estimates in between. Exact safety car, red flag and pit stop times come from `pipeline/ingest_events.py`; without them, the replay estimates them from the laps. `npm test` checks the replay against the timing data.
* **Speed.** Only the open tab of a page is built, query answers are cached until newer data arrives, new data is downloaded in the background, and the chart code is fetched while the first page is being read.
* **Links.** Every selection lives in the address (`/race?year=1988&round=16`, `/drivers?view=compare&drivers=ayrton-senna,alain-prost`, `/lab?...&show=lap&a=VER&b=NOR&camera=heli&t=31.50`), so a link opens the same view, including the 3D Lab's camera and the moment on the lap. `app/lib/links.py` uses stable ids, ignores values that no longer exist, and changes the address only when the visitor changes something, so the Back button works. **Copy link** always copies the complete view.
* **Design.** `app/lib/ui.py` holds the design system and `app/lib/icons.py` the icon set (two layers per icon, so the accent part can move). The accent color is a CSS variable, `--livery`: each page sets it from the driver, team or winner on screen, and visitors can pin a team. Page changes, tabs and charts are animated in CSS, and all of it is switched off for visitors who prefer reduced motion. Display type is Saira Extra Condensed (SIL Open Font License).
* **App.** `app/` is a multipage Streamlit app. It reads the warehouse read-only and caches each query for an hour.

## How the data stays fresh

`.github/workflows/refresh.yml` runs every four hours and again on Saturday and Sunday evenings (after qualifying/sprint and after the race). Each run:

1. restores the FastF1 lake from the `data-latest` release,
2. runs `python pipeline/run.py` (ingest → load → `dbt build` → models),
3. smoke-tests every page against the new warehouse,
4. uploads `f1.duckdb`, `build_report.json` and the lake tarball to the `data-latest` release.

The deployed app downloads `f1.duckdb` from that release and checks for a newer one every hour in the background, so no redeploy is needed. The first runs work through the lap-data backfill, newest first, about 45 minutes of downloading per run. With OpenF1 (2023 onwards) that takes roughly two to three days of scheduled runs.

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-pipeline.txt

python pipeline/run.py --skip-fastf1        # F1DB only, about 1 minute
python pipeline/run.py --max-sessions 20    # add the 20 most recent FastF1 sessions

F1_OFFLINE=1 streamlit run app/main.py      # use the local warehouse instead of downloading
pytest -q tests                             # every page and both compare modes
```

| Environment variable | Default | Meaning |
|---|---|---|
| `F1_DATA_DIR` | `./data` | Lake, caches and warehouse |
| `F1_DATA_URL` | the `data-latest` release asset | Where the app downloads the warehouse from |
| `F1_OFFLINE` | unset | `1` = never download; use the local `data/f1.duckdb` |

## Deploy (Streamlit Community Cloud)

1. Run **Refresh data** once so the `data-latest` release exists.
2. On share.streamlit.io, choose **New app**, pick this repository, set the branch to `main` and the main file to `app/main.py`.
3. Deploy. The app installs `requirements.txt` (app dependencies only) and downloads the warehouse when it starts.

## Repository layout

```
app/            Streamlit app: main.py, views/ (one file per page), lib/ (data access, UI kit), static/ (fonts)
pipeline/       ingest_f1db.py, ingest_fastf1.py, load_warehouse.py, analytics.py, run.py, config.py
dbt/            models/staging, models/marts, macros, seeds (team colours), tests
tests/          Streamlit AppTest smoke tests
.github/        ci.yml (build + tests on every push), refresh.yml (scheduled data refresh + release)
```

## Data and credits

* [F1DB](https://github.com/f1db/f1db): results, qualifying, standings, pit stops, entrants and circuits since 1950 (CC BY 4.0).
* [FastF1](https://github.com/theOehrly/Fast-F1): laps, tyres, weather and telemetry from the official live-timing feed.

This is an unofficial project, not affiliated with Formula 1, the FIA or any team. F1 and FORMULA 1 are trademarks of Formula One Licensing B.V.
