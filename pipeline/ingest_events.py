"""Race events for the 3D replay: race-control messages and pit stops with exact times, for every Grand Prix loaded from OpenF1.

Lap data already says when each car crossed each timing line. This adds what happened in between: safety cars, red flags,
penalties, and when each car was in the pit lane. Three small requests per race, so all of 2023 onward takes about ten minutes.

    data/lake/fastf1/<messages|pits>/<year>_<round>_R.parquet     times in seconds on the same clock as laps.lap_start_s
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import pandas as pd

from ingest_fastf1 import OUT, manifest, save
from ingest_openf1 import get, pending, ts

log = logging.getLogger("events-ingest")
MESSAGE_COLUMNS = ["t_s", "category", "flag", "scope", "driver_number", "lap_number", "message"]
PIT_COLUMNS = ["t_s", "driver_number", "lap_number", "lane_s", "stop_s"]


def tables(sk: int, key: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    laps = pd.DataFrame(get("laps", session_key=sk))
    if laps.empty:
        raise RuntimeError("no laps published")
    zero = ts(laps.date_start).min()                       # what laps.lap_start_s counts from

    def table(endpoint: str, columns: list[str], rename: dict) -> pd.DataFrame:
        d = pd.DataFrame(get(endpoint, session_key=sk))
        if d.empty:
            d = pd.DataFrame(columns=["date", *rename, *columns])
        d["t_s"] = (ts(d.date) - zero).dt.total_seconds()
        d = d.drop(columns=[v for v in rename.values() if v in d]).rename(columns=rename).reindex(columns=columns).sort_values("t_s")
        for c in columns:
            d[c] = pd.to_numeric(d[c], errors="coerce").astype(float) if c in ("t_s", "driver_number", "lap_number", "lane_s", "stop_s") else d[c].astype("string")
        for k, v in reversed(list(key.items())):
            d.insert(0, k, v)
        return d.reset_index(drop=True)
    return (table("race_control", MESSAGE_COLUMNS, {}),
            table("pit", PIT_COLUMNS, {"lane_duration": "lane_s", "stop_duration": "stop_s"}))


def run(budget_min: float = 20) -> dict:
    m = manifest()
    if m.empty:
        return {"loaded": 0, "remaining": 0}
    m = m[(m.session == "R") & (m.status == "ok") & (m.get("source") == "openf1")]
    want = {(int(r.year), int(r.round)) for r in m.itertuples() if not (OUT / "pits" / f"{int(r.year)}_{int(r.round):02d}_R.parquet").exists()}
    if not want:
        return {"loaded": 0, "remaining": 0}
    t0, done, failed = time.time(), 0, 0
    sessions = pending(datetime.now(timezone.utc), sorted({y for y, _ in want}, reverse=True), loaded_too=True)
    todo = sorted((s for s in sessions if s["session"] == "R" and (s["year"], s["round"]) in want), key=lambda s: (-s["year"], -s["round"]))
    for s in todo:
        if (time.time() - t0) / 60 > budget_min:
            break
        key = {"year": s["year"], "round": s["round"], "session": "R"}
        try:
            messages, pits = tables(s["session_key"], key)
            save("messages", messages, key, empty=True)
            save("pits", pits, key, empty=True)
            done += 1
        except Exception as e:                              # the replay falls back to what the lap data says
            failed += 1
            log.warning("no events for %s %s: %s", s["year"], s["round"], e)
    return {"loaded": done, "failed": failed, "remaining": len(want) - done, "minutes": round((time.time() - t0) / 60, 1)}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    print(run())
