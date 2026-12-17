"""Paths and settings shared by every pipeline step."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("F1_DATA_DIR", ROOT / "data"))
RAW = DATA / "raw"                 # third-party sources as downloaded (F1DB git checkout, FastF1 cache)
LAKE = DATA / "lake"               # normalised Parquet, one folder per source
F1DB_REPO = "https://github.com/f1db/f1db"
F1DB_DIR = RAW / "f1db"
FASTF1_CACHE = RAW / "fastf1_cache"
WAREHOUSE = DATA / "f1.duckdb"

FASTF1_FIRST_SEASON = 2018         # full lap timing and telemetry are available from here on
FASTF1_SESSIONS = ["Q", "S", "R"]  # qualifying, sprint, race
TELEMETRY_STEP_M = 10              # resample fastest-lap telemetry to one sample every 10 m

for p in (RAW, LAKE, FASTF1_CACHE):
    p.mkdir(parents=True, exist_ok=True)
