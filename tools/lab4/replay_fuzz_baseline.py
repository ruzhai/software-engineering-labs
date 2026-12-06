"""Reconstruct baseline source and replay a saved Atheris seed under Linux.

Usage: python tools/lab4/replay_fuzz_baseline.py PATH_TO_LINUX_PYTHON [--baseline-archive PATH]
On Windows this wrapper invokes the supplied Linux Python through WSL.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common import add_root_args, materialize_baseline, resolve_evidence_root, resolve_project_root

BASELINE = "7f15722c7163fc6c275d9675a599d22b6674dbc6"


def main() -> int:
    parser = argparse.ArgumentParser()
    add_root_args(parser)
    parser.add_argument(
        "linux_python", help="Linux Python executable, e.g. /opt/hotel-lab4-venv/bin/python"
    )
    parser.add_argument("--seed", default="overflow")
    parser.add_argument("--runs", default="1")
    args = parser.parse_args()
    project_root = resolve_project_root(args.project_root)
    evidence_root = resolve_evidence_root(args.evidence_root, project_root)

    with tempfile.TemporaryDirectory(prefix="lab4-fuzz-baseline-") as temp:
        copy = Path(temp)
        materialize_baseline(
            copy, project_root, BASELINE, args.baseline_archive, paths=("src", "tests")
        )
        if not (copy / "pyproject.toml").exists():
            shutil.copy2(project_root / "pyproject.toml", copy / "pyproject.toml")
        (copy / "tools/lab4").mkdir(parents=True, exist_ok=True)
        shutil.copy2(
            project_root / "tools/lab4/fuzz_inventory.py", copy / "tools/lab4/fuzz_inventory.py"
        )
        seed = evidence_root / "fuzz/corpus" / args.seed
        if not seed.is_file():
            raise SystemExit(f"seed not found: {seed}")
        shutil.copy2(seed, copy / args.seed)
        if sys.platform == "win32":
            command = [
                "wsl",
                "-d",
                "Ubuntu",
                "--cd",
                str(copy),
                "--",
                args.linux_python,
                "tools/lab4/fuzz_inventory.py",
                args.seed,
                "-runs=" + args.runs,
            ]
            result = subprocess.run(command, cwd=copy)
        else:
            result = subprocess.run(
                [
                    args.linux_python,
                    "tools/lab4/fuzz_inventory.py",
                    args.seed,
                    "-runs=" + args.runs,
                ],
                cwd=copy,
            )
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
