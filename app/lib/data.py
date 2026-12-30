"""Read-only access to the warehouse. Locally it uses data/f1.duckdb; when deployed it downloads the
latest build that the scheduled GitHub Action publishes as a release asset, and re-checks every hour."""
from __future__ import annotations

import os
import time
import urllib.request
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
LOCAL = Path(os.environ.get("F1_WAREHOUSE", ROOT / "data" / "f1.duckdb"))
DATA_URL = os.environ.get("F1_DATA_URL", "https://github.com/EtayWineman/f1-analytics/releases/download/data-latest/f1.duckdb")
REFRESH_S = 3600


def _ensure_warehouse() -> Path:
    if LOCAL.exists() and (os.environ.get("F1_OFFLINE") or time.time() - LOCAL.stat().st_mtime < REFRESH_S):
        return LOCAL
    try:
        LOCAL.parent.mkdir(parents=True, exist_ok=True)
        tmp = LOCAL.with_suffix(".download")
        urllib.request.urlretrieve(DATA_URL, tmp)
        tmp.replace(LOCAL)
    except Exception:
        if not LOCAL.exists():
            raise
    return LOCAL


@st.cache_resource(ttl=REFRESH_S, show_spinner="Loading the latest F1 data…")
def connection():
    return duckdb.connect(str(_ensure_warehouse()), read_only=True)


@st.cache_data(ttl=REFRESH_S, show_spinner=False)
def q(sql: str, params: tuple | None = None) -> pd.DataFrame:
    """Run a read-only query; results are cached for an hour."""
    cur = connection().cursor()
    args = [p.item() if hasattr(p, "item") else p for p in params] if params else None   # numpy scalars -> Python
    df = cur.execute(sql, args).df()
    # DuckDB returns pandas' nullable types, whose missing value raises in comparisons. Use plain numbers with NaN.
    for col, dtype in df.dtypes.items():
        if isinstance(dtype, pd.api.extensions.ExtensionDtype) and pd.api.types.is_numeric_dtype(dtype):
            if pd.api.types.is_bool_dtype(dtype):
                df[col] = df[col].astype(object).where(df[col].notna(), None) if df[col].isna().any() else df[col].astype(bool)
            else:
                df[col] = df[col].astype(float) if df[col].isna().any() else df[col].astype(dtype.numpy_dtype)
    return df


def has_laps(year: int | None = None) -> bool:
    sql = "select count(*) from raw.ff1_laps" + (" where year = ?" if year else "")
    return q(sql, (year,) if year else None).iloc[0, 0] > 0


def meta() -> dict:
    m = q("select built_at, f1db_commit from raw.pipeline_meta")
    last = q("select max(race_date) d, arg_max(official_name, race_key) n from marts.fct_results where session='R'")
    laps = q("select max(year*100+round) k, count(distinct year*100+round) n from raw.ff1_laps where session='R'")
    return {"built_at": m.built_at.iloc[0], "commit": (m.f1db_commit.iloc[0] or "")[:7],
            "last_race": last.n.iloc[0], "last_race_date": last.d.iloc[0],
            "lap_races": int(laps.n.iloc[0] or 0)}


def seasons() -> list[int]:
    return q("select distinct year from marts.fct_results order by year desc").year.tolist()


def current_teams() -> pd.DataFrame:
    """Teams of the latest season, best first, with their colors."""
    return q("""select constructor_id, constructor_name, color from marts.constructor_season
                where year = (select max(year) from marts.constructor_season) and color is not null
                order by championship_position nulls last, championship_points desc""")
