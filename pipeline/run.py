"""Run the whole pipeline: ingest -> load -> dbt build (models + tests) -> statistical models.

    python pipeline/run.py                     # everything, FastF1 incremental (default 40 sessions)
    python pipeline/run.py --skip-fastf1       # F1DB only (fast; what CI uses)
    python pipeline/run.py --max-sessions 150  # bigger lap-data batch (backfill)

Lap data source (--source auto): FastF1 when F1_USERNAME / F1_PASSWORD are set (an F1 TV Access account, needed
for F1 live timing since October 2026; covers 2018+), otherwise OpenF1 (free, 2023+).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import analytics  # noqa: E402
import ingest_f1db  # noqa: E402
import load_warehouse  # noqa: E402
from config import DATA, ROOT, WAREHOUSE  # noqa: E402


def step(name, fn, report):
    t = time.time()
    print(f"\n=== {name}", flush=True)
    out = fn()
    report["steps"].append({"step": name, "seconds": round(time.time() - t, 1), "result": out})
    print(f"    done in {time.time() - t:.1f}s: {json.dumps(out, default=str)[:300]}", flush=True)
    return out


def dbt_build():
    env = {**os.environ, "F1_WAREHOUSE": str(WAREHOUSE), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    p = subprocess.run(["dbt", "build", "--profiles-dir", ".", "--project-dir", "."], cwd=ROOT / "dbt", env=env,
                       capture_output=True, text=True)
    print(p.stdout[-3000:])
    if p.returncode != 0:
        print(p.stderr[-2000:])
        raise SystemExit("dbt build failed (a model or a data test). See the log above.")
    last = [line for line in p.stdout.splitlines() if "Done." in line]
    return last[-1].split("Done.")[-1].strip() if last else "ok"


def compact():
    """Rewrite the file without the space that rebuilt tables left behind: visitors wait for this download when the app wakes up."""
    import duckdb
    small = WAREHOUSE.with_suffix(".compact")
    small.unlink(missing_ok=True)
    before = WAREHOUSE.stat().st_size
    con = duckdb.connect()
    con.execute(f"ATTACH '{WAREHOUSE.as_posix()}' AS a (READ_ONLY); ATTACH '{small.as_posix()}' AS b; COPY FROM DATABASE a TO b; DETACH a; DETACH b")
    con.close()
    small.replace(WAREHOUSE)
    return {"mb": [round(before / 1e6, 1), round(WAREHOUSE.stat().st_size / 1e6, 1)]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-fastf1", action="store_true")
    ap.add_argument("--max-sessions", type=int, default=40)
    ap.add_argument("--budget-min", type=float, default=50)
    ap.add_argument("--source", choices=["auto", "fastf1", "openf1"], default="auto")
    a = ap.parse_args()
    report = {"started_at": datetime.now(timezone.utc).isoformat(), "steps": []}
    step("ingest F1DB", ingest_f1db.run, report)
    if not a.skip_fastf1:
        import logging
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
        logging.getLogger("fastf1").setLevel(logging.ERROR)
        source = a.source
        if source == "auto":
            source = "fastf1" if os.environ.get("F1_USERNAME") and os.environ.get("F1_PASSWORD") else "openf1"
        if source == "fastf1":
            import ingest_fastf1
            step("ingest lap data (FastF1)", lambda: ingest_fastf1.run(a.max_sessions, None, a.budget_min), report)
        else:
            import ingest_openf1
            step("ingest lap data (OpenF1)", lambda: ingest_openf1.run(a.max_sessions, None, a.budget_min), report)
        import ingest_events
        try:
            step("ingest race events (OpenF1)", ingest_events.run, report)
        except Exception as e:                   # an extra for the 3D replay: never hold back the results
            print(f"    race events skipped: {type(e).__name__}: {e}", flush=True)
    if WAREHOUSE.exists():
        WAREHOUSE.unlink()                       # rebuilt from the lake every run: deterministic and cheap
    step("load warehouse", lambda: {"tables": len(load_warehouse.run())}, report)
    step("dbt build", dbt_build, report)
    step("models", analytics.run, report)
    step("compact", compact, report)
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    report["warehouse_mb"] = round(WAREHOUSE.stat().st_size / 1e6, 1)
    (DATA / "build_report.json").write_text(json.dumps(report, indent=2, default=str))
    print(f"\nWarehouse: {WAREHOUSE} ({report['warehouse_mb']} MB)")


if __name__ == "__main__":
    main()
