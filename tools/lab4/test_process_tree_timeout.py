"""Acceptance check: a timed-out evidence run must not leave a live grandchild."""

import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import run_evidence  # noqa: E402


def test_timeout_kills_descendants(tmp_path):
    marker = tmp_path / "late.txt"
    grandchild = tmp_path / "grandchild.py"
    grandchild.write_text(
        "import sys, time\n"
        "from pathlib import Path\n"
        "time.sleep(2.5)\n"
        "Path(sys.argv[1]).write_text('still alive')\n",
        encoding="utf-8",
    )
    parent = tmp_path / "parent.py"
    parent.write_text(
        "import subprocess, sys, time\n"
        "subprocess.Popen([sys.executable, sys.argv[1], sys.argv[2]])\n"
        "time.sleep(30)\n",
        encoding="utf-8",
    )

    started = time.monotonic()
    stdout, stderr, code = run_evidence.run_with_timeout(
        [sys.executable, str(parent), str(grandchild), str(marker)],
        cwd=tmp_path,
        env=None,
        timeout=2,
    )
    assert code == 124
    assert b"EVIDENCE RUNNER TIMEOUT" in stderr
    assert b"EVIDENCE RUNNER CLEANUP:" in stderr
    assert time.monotonic() - started < 15

    time.sleep(3)
    assert not marker.exists(), "grandchild survived the timeout and kept writing"
