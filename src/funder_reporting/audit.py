"""Audit trail: what went in, what came out, and what was found, for every run."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from .config import Config


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]


def write_manifest(cfg: Config, run_id: str, period: str, started: datetime,
                   result: dict, reports: list[Path]) -> Path:
    raw = cfg.path("raw")
    con = duckdb.connect(str(cfg.path("warehouse")))
    try:
        exception_counts = dict(con.execute(
            "SELECT check_code, COUNT(*) FROM gold.exceptions WHERE period = ? GROUP BY 1",
            [period]).fetchall())
        con.execute("""CREATE SCHEMA IF NOT EXISTS audit;
                       CREATE TABLE IF NOT EXISTS audit.run_log (
                           run_id VARCHAR, period VARCHAR, source VARCHAR,
                           started_at TIMESTAMP, finished_at TIMESTAMP,
                           exceptions INTEGER, manifest VARCHAR)""")
        finished = datetime.now(timezone.utc)
        manifest_path = cfg.path("audit") / f"run_{run_id}.json"
        con.execute("INSERT INTO audit.run_log VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [run_id, period, cfg.settings["source"], started, finished,
                     sum(exception_counts.values()), str(manifest_path.relative_to(cfg.root))])
    finally:
        con.close()

    manifest = {
        "run_id": run_id,
        "period": period,
        "source": cfg.settings["source"],
        "started_at": started.isoformat(),
        "finished_at": finished.isoformat(),
        "inputs": {p.name: {"sha256": sha256(p), "rows": result["bronze_rows"].get(p.stem)}
                   for p in sorted(raw.glob("*.csv"))},
        "gold_rows": result["gold_rows"],
        "exceptions_this_period": exception_counts,
        "outputs": {str(p.relative_to(cfg.root)): sha256(p)
                    for p in list(result["powerbi_files"]) + list(reports)},
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path
