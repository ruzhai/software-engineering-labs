"""Reconstruct baseline source and replay the saved Atheris seed under Linux.

Usage: python tools/lab4/replay_fuzz_baseline.py PATH_TO_LINUX_PYTHON
On Windows this wrapper invokes the supplied Linux Python through WSL.
"""

from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "7f15722c7163fc6c275d9675a599d22b6674dbc6"

with tempfile.TemporaryDirectory(prefix="lab4-fuzz-baseline-") as temp:
    copy = Path(temp)
    paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", BASELINE, "--", "src"], cwd=ROOT, text=True
    ).splitlines()
    for filename in paths:
        target = copy / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            subprocess.check_output(["git", "show", BASELINE + ":" + filename], cwd=ROOT)
        )
    (copy / "tools/lab4").mkdir(parents=True)
    shutil.copy2(ROOT / "tools/lab4/fuzz_inventory.py", copy / "tools/lab4/fuzz_inventory.py")
    shutil.copy2(ROOT / "analyze/fuzz/corpus/overflow", copy / "overflow")
    if os.name == "nt":
        command = [
            "wsl",
            "-d",
            "Ubuntu",
            "--cd",
            str(copy),
            "--",
            sys.argv[1],
            "tools/lab4/fuzz_inventory.py",
            "overflow",
            "-runs=1",
        ]
    else:
        command = [sys.argv[1], "tools/lab4/fuzz_inventory.py", "overflow", "-runs=1"]
    result = subprocess.run(command, cwd=copy)
    raise SystemExit(result.returncode)
