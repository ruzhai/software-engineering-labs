"""Replay each incoming planted change in an independent temporary project."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "7f15722c7163fc6c275d9675a599d22b6674dbc6"
CASES = [
    ("INJ-05", "src/hotel/m04_inventory/service.py", "test_inventory_query_uses_requested_date"),
    ("INJ-01", "src/hotel/m04_inventory/repository.py", "test_stock_boundary"),
    ("INJ-02", "src/hotel/m09_audit/repository.py", "test_audit_filter_is_data_not_sql"),
    ("INJ-03", "src/hotel/m09_audit/service.py", "test_missing_deletion_is_business_error"),
    ("INJ-04", "src/hotel/m10_notify/service.py", "test_foreign_store_notification_is_denied"),
]


def run(command, cwd, output):
    started = time.monotonic()
    result = subprocess.run(command, cwd=cwd, capture_output=True, timeout=180)
    output.with_suffix(".stdout.txt").write_bytes(result.stdout)
    output.with_suffix(".stderr.txt").write_bytes(result.stderr)
    return {
        "command": command,
        "exit_code": result.returncode,
        "seconds": round(time.monotonic() - started, 3),
    }


def main():
    out = ROOT / "analyze/mutations"
    out.mkdir(parents=True, exist_ok=True)
    summary = []
    for case_id, filename, test in CASES:
        with tempfile.TemporaryDirectory(prefix="lab4-mutant-") as temp:
            copy = Path(temp)
            # Reconstruct the frozen baseline even after later repair commits.
            for folder in ("src", "tests"):
                files = subprocess.check_output(
                    ["git", "ls-tree", "-r", "--name-only", BASELINE, "--", folder],
                    cwd=ROOT,
                    text=True,
                ).splitlines()
                for f in files:
                    target = copy / f
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(
                        subprocess.check_output(["git", "show", BASELINE + ":" + f], cwd=ROOT)
                    )
            shutil.copy2(ROOT / "pyproject.toml", copy / "pyproject.toml")
            shutil.copy2(
                ROOT / "tests/test_lab4_injection_guards.py",
                copy / "tests/test_lab4_injection_guards.py",
            )
            if case_id == "INJ-05":
                mutant = out / "INJ-05-source.py"
                original = (copy / filename).read_text(encoding="utf-8")
                changed = original.replace(
                    "return self.ensure_row(conn, room_type_id, on_date)",
                    "return self.ensure_row(conn, room_type_id, unknown_date)",
                    1,
                )
                assert changed != original
                mutant.write_text(changed, encoding="utf-8")
            else:
                mutant = ROOT / "analyze/intake-20261206/modified-source" / filename
            shutil.copy2(mutant, copy / filename)
            record = {
                "id": case_id,
                "file": filename,
                "test": test,
                "mutant_sha256": hashlib.sha256(mutant.read_bytes()).hexdigest(),
            }
            record["regression"] = run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "tests/test_lab4_injection_guards.py::" + test,
                    "-ra",
                    "--tb=short",
                    "--junitxml=" + str(out / (case_id + ".xml")),
                ],
                copy,
                out / (case_id + "-pytest"),
            )
            record["pylint"] = run(
                [
                    sys.executable,
                    "-m",
                    "pylint",
                    filename,
                    "--rcfile=" + str(ROOT / "pyproject.toml"),
                    "-f",
                    "json",
                ],
                copy,
                out / (case_id + "-pylint"),
            )
            record["bandit"] = run(
                [sys.executable, "-m", "bandit", filename, "-f", "json"],
                copy,
                out / (case_id + "-bandit"),
            )
            summary.append(record)
            print(case_id, "guard exit", record["regression"]["exit_code"], flush=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
