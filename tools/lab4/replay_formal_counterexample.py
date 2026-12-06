"""Replay ESBMC's abstract counterexample against baseline and injected SQLite repositories."""

from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import runpy
import sqlite3
import sys
import tempfile

from common import add_root_args, materialize_baseline, resolve_evidence_root, resolve_project_root

BASELINE = "7f15722c7163fc6c275d9675a599d22b6674dbc6"


def main() -> int:
    parser = argparse.ArgumentParser()
    add_root_args(parser)
    parser.add_argument("--out", default="recheck-20261206/ESBMC/sqlite-counterexample.json")
    args = parser.parse_args()
    project_root = resolve_project_root(args.project_root)
    evidence_root = resolve_evidence_root(args.evidence_root, project_root)

    with tempfile.TemporaryDirectory(prefix="lab4-formal-baseline-") as temp:
        baseline = Path(temp)
        materialize_baseline(
            baseline, project_root, BASELINE, args.baseline_archive, paths=("src",)
        )
        sys.path.insert(0, str(baseline / "src"))
        from hotel.m04_inventory.repository import InventoryRepository as OriginalRepository

        mutant_path = (
            evidence_root / "intake-20261206/modified-source/src/hotel/m04_inventory/repository.py"
        )
        mutant = runpy.run_path(str(mutant_path))["InventoryRepository"]

        results = {}
        for label, repo_type in [("original", OriginalRepository), ("injected", mutant)]:
            conn = sqlite3.connect(":memory:")
            conn.execute(
                "CREATE TABLE daily_inventory"
                " (room_type_id TEXT, inv_date TEXT, online_limit INTEGER, online_sold INTEGER)"
            )
            conn.execute("INSERT INTO daily_inventory VALUES ('rt', '2026-11-20', 64, 19)")
            accepted = repo_type(conn).try_reserve_online("rt", date(2026, 11, 20), 46)
            sold = conn.execute("SELECT online_sold FROM daily_inventory").fetchone()[0]
            results[label] = {
                "accepted": accepted,
                "limit": 64,
                "sold_before": 19,
                "qty": 46,
                "sold_after": sold,
            }
            conn.close()

    assert results["original"]["sold_after"] == 19
    assert results["injected"]["sold_after"] == 65
    out = evidence_root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
