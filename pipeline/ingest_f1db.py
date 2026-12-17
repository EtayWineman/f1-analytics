"""Ingest F1DB (https://github.com/f1db/f1db), every season since 1950, into Parquet.

F1DB keeps its data as YAML in git, one folder per race. We clone (or pull) the repository and flatten:
  * entity folders (drivers, constructors, circuits, ...) -> one table each
  * per-race files (race-results.yml, qualifying-results.yml, ...) -> one table per file name
  * per-season files (driver-standings.yml, ...) -> one table per file name
Every row gets `year`, `round` and `race_slug` so tables join on (year, round).
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

import pandas as pd
import yaml

from config import F1DB_DIR, F1DB_REPO, LAKE

try:
    Loader = yaml.CSafeLoader
except AttributeError:  # pragma: no cover
    Loader = yaml.SafeLoader

OUT = LAKE / "f1db"
ENTITIES = ["drivers", "constructors", "circuits", "grands-prix", "countries", "continents",
            "engine-manufacturers", "engines", "chassis", "entrants", "tyre-manufacturers"]


def sync_repo() -> str:
    """Clone F1DB on first run, fast-forward afterwards. Returns the commit we read."""
    if (F1DB_DIR / ".git").exists():
        subprocess.run(["git", "-C", str(F1DB_DIR), "fetch", "--depth", "1", "origin"], check=True)
        subprocess.run(["git", "-C", str(F1DB_DIR), "reset", "--hard", "origin/HEAD"], check=True)
    else:
        subprocess.run(["git", "clone", "--depth", "1", F1DB_REPO, str(F1DB_DIR)], check=True)
    return subprocess.run(["git", "-C", str(F1DB_DIR), "log", "-1", "--format=%H %cI"],
                          check=True, capture_output=True, text=True).stdout.strip()


def load(path: Path):
    with open(path, encoding="utf-8") as f:
        return yaml.load(f, Loader=Loader)


def flat(row: dict) -> dict:
    """Keep scalars; store lists/dicts as JSON text so every table is rectangular."""
    return {k: (json.dumps(v, default=str) if isinstance(v, (list, dict)) else v) for k, v in row.items()}


def snake(name: str) -> str:
    return name.replace("-", "_")


def write(name: str, rows: list[dict]) -> int:
    if not rows:
        return 0
    df = pd.DataFrame(rows)
    for c in df.columns:  # mixed int/str columns (e.g. position "DNF") -> text, so Parquet stays typed
        if df[c].dtype == object:
            df[c] = df[c].map(lambda v: None if v is None else str(v) if not isinstance(v, str) else v)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT / f"{snake(name)}.parquet", index=False)
    return len(df)


def run() -> dict:
    t0 = time.time()
    commit = sync_repo()
    src = F1DB_DIR / "src" / "data"
    counts = {}
    for ent in ENTITIES:
        d = src / ent
        if d.exists():
            counts[ent] = write(ent, [flat(load(p)) for p in sorted(d.glob("*.yml"))])
    race_tables: dict[str, list] = {}
    season_tables: dict[str, list] = {}
    for sdir in sorted((src / "seasons").iterdir()):
        if not sdir.name.isdigit():
            continue
        year = int(sdir.name)
        for f in sdir.glob("*.yml"):
            data = load(f) or []
            for r in data if isinstance(data, list) else [data]:
                season_tables.setdefault(f.stem, []).append({"year": year, **flat(r)})
        for rdir in sorted((sdir / "races").glob("*")):
            m = re.match(r"(\d+)-(.+)", rdir.name)
            if not m:
                continue
            key = {"year": year, "round": int(m.group(1)), "race_slug": m.group(2)}
            for f in rdir.glob("*.yml"):
                data = load(f) or []
                rows = data if isinstance(data, list) else [data]
                race_tables.setdefault(f.stem, []).extend({**key, **flat(r)} for r in rows)
    for name, rows in race_tables.items():
        counts[name if name != "race" else "races"] = write(name if name != "race" else "races", rows)
    for name, rows in season_tables.items():
        counts["season_" + snake(name)] = write("season_" + name, rows)
    meta = {"source": "f1db", "commit": commit, "seconds": round(time.time() - t0, 1), "tables": counts}
    (OUT / "_meta.json").write_text(json.dumps(meta, indent=2))
    return meta


if __name__ == "__main__":
    m = run()
    print(json.dumps({k: v for k, v in m.items() if k != "tables"}), "|", len(m["tables"]), "tables")
    for k, v in sorted(m["tables"].items()):
        print(f"  {k:40s} {v:>8,}")
