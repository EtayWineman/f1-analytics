"""Read-only access to the warehouse. Locally it uses data/f1.duckdb; when deployed it downloads the
latest build that the scheduled GitHub Action publishes as a release asset, and checks for a newer one every hour
in the background, so no visitor waits for a download."""
from __future__ import annotations

import os
import threading
import time
import urllib.request
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
LOCAL = Path(os.environ.get("F1_WAREHOUSE", ROOT / "data" / "f1.duckdb"))
DATA_URL = os.environ.get("F1_DATA_URL", "https://github.com/EtayWineman/f1-analytics/releases/download/data-latest/f1.duckdb")
REFRESH_S = 3600             # how often to look for a newer build
KEEP_S = 6 * 3600            # cached answers; cleared as soon as a newer build is in place


class _Store:
    """The open warehouse, and when we last looked for a newer one."""
    con = None
    path: Path | None = None
    tag = None                   # the release asset's version
    checked = 0.0
    busy = threading.Lock()


def _remote_tag() -> str | None:
    with urllib.request.urlopen(urllib.request.Request(DATA_URL, method="HEAD"), timeout=20) as r:
        return r.headers.get("ETag") or r.headers.get("Last-Modified")


def _download() -> Path:
    # A new name every time: DuckDB keeps one instance per path, so reopening the same name could return the old data.
    LOCAL.parent.mkdir(parents=True, exist_ok=True)
    new = LOCAL.with_name(f"live-{time.time_ns()}.duckdb")
    part = new.with_suffix(".part")
    try:
        urllib.request.urlretrieve(DATA_URL, part)
        part.replace(new)
    finally:
        part.unlink(missing_ok=True)
    return new


@st.cache_resource(show_spinner="Loading the latest F1 data…")
def _store() -> _Store:
    s = _Store()
    saved = sorted(LOCAL.parent.glob("live-*.duckdb")) if LOCAL.parent.exists() else []
    if LOCAL.exists():
        s.path = LOCAL
    elif saved:
        s.path = saved[-1]
    else:
        s.path, s.checked = _download(), time.time()
    s.con = duckdb.connect(str(s.path), read_only=True)
    return s


def _refresh(s: _Store):
    """Runs in the background: fetch a newer build if there is one, open it, and only then switch to it."""
    try:
        tag = _remote_tag()
        if tag and tag == s.tag:
            return
        new = _download()
        con = duckdb.connect(str(new), read_only=True)
        built = "select built_at from raw.pipeline_meta"
        fresh = con.execute(built).fetchone() != s.con.execute(built).fetchone()
        old, s.con, s.path, s.tag = s.path, con, new, tag
        if fresh:
            st.cache_data.clear()
        if old and old != LOCAL and old != new:
            old.unlink(missing_ok=True)
    except Exception as e:                        # offline, or a build being replaced right now: keep what we have
        print(f"data refresh skipped: {type(e).__name__}: {e}")
    finally:
        s.busy.release()


def connection():
    s = _store()
    if not os.environ.get("F1_OFFLINE") and time.time() - s.checked > REFRESH_S and s.busy.acquire(blocking=False):
        s.checked = time.time()
        threading.Thread(target=_refresh, args=(s,), daemon=True).start()
    return s.con


@st.cache_data(ttl=KEEP_S, show_spinner=False)
def _q(sql: str, params: tuple | None = None) -> pd.DataFrame:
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


def q(sql: str, params: tuple | None = None) -> pd.DataFrame:
    """Run a read-only query. Answers are kept until a newer build of the data arrives."""
    connection()                                  # starts the hourly check even when every answer is already cached
    return _q(sql, params)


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
