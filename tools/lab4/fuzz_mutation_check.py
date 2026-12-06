"""Run the fuzz harness on baseline and on a known oversell mutant.

The baseline run must exit 0. The mutant run must raise the inventory
invariant and leave a saved crash artifact. Any other combination is a
harness failure, not a detection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from common import add_root_args, materialize_baseline, resolve_evidence_root, resolve_project_root

BASELINE = "7f15722c7163fc6c275d9675a599d22b6674dbc6"
MUTANT_FILE = "src/hotel/m04_inventory/repository.py"


def wsl_path(path: Path) -> str:
    resolved = str(path.resolve()).replace("\\", "/")
    return f"/mnt/{resolved[0].lower()}{resolved[2:]}"


HARNESSES = ("fuzz_inventory.py", "fuzz_numeric.py")
SEED = "oversell-3"


def run_case(python: str, workdir: Path, harness: str, artifact_dir: Path, output: Path) -> dict:
    artifact_dir.mkdir(parents=True, exist_ok=True)
    failures = workdir / "tools/lab4/failures"
    if failures.is_dir():
        shutil.rmtree(failures)
    command = [
        "wsl",
        "-d",
        "Ubuntu",
        "--cd",
        str(workdir),
        "--",
        python,
        f"tools/lab4/{harness}",
        SEED,
        "-runs=1",
        f"-artifact_prefix={wsl_path(artifact_dir)}/",
    ]
    started = time.monotonic()
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
    output.with_suffix(".stdout.txt").write_text(result.stdout, encoding="utf-8")
    output.with_suffix(".stderr.txt").write_text(result.stderr, encoding="utf-8")
    copied = []
    if failures.is_dir():
        for sample in failures.iterdir():
            if sample.is_file():
                shutil.copy2(sample, artifact_dir / sample.name)
                copied.append(sample.name)
    combined = result.stdout + result.stderr
    result_data = {
        "command": command,
        "exit_code": result.returncode,
        "seconds": round(time.monotonic() - started, 3),
        "assertion_error": "AssertionError" in combined,
        "stderr_tail": result.stderr[-2000:],
        "artifacts": sorted(path.name for path in artifact_dir.iterdir() if path.is_file()),
    }
    if harness == "fuzz_numeric.py":
        result_data["saved_failures"] = sorted(copied)
    return result_data


def main() -> int:
    parser = argparse.ArgumentParser()
    add_root_args(parser)
    parser.add_argument(
        "linux_python", help="Linux Python executable, e.g. /opt/hotel-lab4-venv/bin/python"
    )
    parser.add_argument(
        "--mutant", default=None, help="Mutant source file; defaults to intake INJ-01"
    )
    parser.add_argument("--out", default="recheck-20261206/fuzz-mutation")
    args = parser.parse_args()
    project_root = resolve_project_root(args.project_root)
    evidence_root = resolve_evidence_root(args.evidence_root, project_root)
    mutant = (
        Path(args.mutant)
        if args.mutant
        else evidence_root / "intake-20261206/modified-source" / MUTANT_FILE
    )
    if not mutant.is_file():
        raise SystemExit(f"mutant not found: {mutant}")

    out = Path(args.out)
    if not out.is_absolute():
        out = evidence_root / out
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "baseline_commit": BASELINE,
        "mutant": str(mutant),
        "mutant_sha256": hashlib.sha256(mutant.read_bytes()).hexdigest(),
        "seed": SEED,
        "harnesses": {},
    }

    with tempfile.TemporaryDirectory(prefix="lab4-fuzz-mutation-") as temp:
        workdir = Path(temp)
        shutil.copy2(project_root / "pyproject.toml", workdir / "pyproject.toml")
        (workdir / "tools/lab4").mkdir(parents=True, exist_ok=True)
        for harness in HARNESSES:
            shutil.copy2(project_root / "tools/lab4" / harness, workdir / "tools/lab4" / harness)
        shutil.copy2(evidence_root / "fuzz/corpus/oversell-3", workdir / "oversell-3")

        for harness in HARNESSES:
            materialize_baseline(
                workdir, project_root, BASELINE, args.baseline_archive, paths=("src", "tests")
            )
            stem = Path(harness).stem
            entry = {}
            entry["baseline"] = run_case(
                args.linux_python,
                workdir,
                harness,
                out / f"baseline-{stem}-artifacts",
                out / f"baseline-{stem}",
            )
            shutil.copy2(mutant, workdir / MUTANT_FILE)
            entry["mutant"] = run_case(
                args.linux_python,
                workdir,
                harness,
                out / f"mutant-{stem}-artifacts",
                out / f"mutant-{stem}",
            )
            report["harnesses"][harness] = entry

    def verified(entry: dict) -> bool:
        baseline = entry["baseline"]
        mutant_run = entry["mutant"]
        return (
            baseline["exit_code"] == 0
            and not baseline["artifacts"]
            and mutant_run["exit_code"] != 0
            and mutant_run["assertion_error"]
            and bool(mutant_run["artifacts"])
        )

    report["per_harness"] = {
        harness: "verified" if verified(entry) else "harness_failure"
        for harness, entry in report["harnesses"].items()
    }
    report["verdict"] = (
        "verified"
        if all(status == "verified" for status in report["per_harness"].values())
        else "harness_failure"
    )
    (out / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["verdict"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
