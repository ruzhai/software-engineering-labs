"""Replay ESBMC's abstract counterexample against both real SQLite repositories."""

import json
from pathlib import Path
import runpy
import sqlite3
import sys
from datetime import date

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from hotel.m04_inventory.repository import InventoryRepository

mutant = runpy.run_path(
    str(ROOT / "analyze/intake-20261206/modified-source/src/hotel/m04_inventory/repository.py")
)["InventoryRepository"]
results = {}
for label, repo_type in [("original", InventoryRepository), ("injected", mutant)]:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE daily_inventory (room_type_id TEXT, inv_date TEXT, online_limit INTEGER, online_sold INTEGER)"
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
out = ROOT / "analyze/ESBMC/sqlite-counterexample.json"
out.write_text(json.dumps(results, indent=2), encoding="utf-8")
print(out)
