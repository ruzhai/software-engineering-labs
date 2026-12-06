"""Run a command and preserve output, exit status, timestamps and source hashes."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]


def source_hashes():
    return {
        str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((ROOT / "src").rglob("*.py"))
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "command": command,
        "cwd": str(ROOT),
        "started": datetime.now(timezone.utc).isoformat(),
        "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "source_sha256": source_hashes(),
    }
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    start = time.monotonic()
    try:
        result = subprocess.run(
            command, cwd=ROOT, env=env, capture_output=True, timeout=args.timeout
        )
        stdout, stderr, code = result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as exc:
        stdout, stderr, code = exc.stdout or b"", exc.stderr or b"", 124
        stderr += b"\nEVIDENCE RUNNER TIMEOUT\n"
    out.with_suffix(".stdout.txt").write_bytes(stdout)
    out.with_suffix(".stderr.txt").write_bytes(stderr)
    metadata.update(
        exit_code=code,
        seconds=round(time.monotonic() - start, 3),
        finished=datetime.now(timezone.utc).isoformat(),
    )
    out.with_suffix(".meta.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"{args.out}: exit={code}, seconds={metadata['seconds']}", flush=True)
    print(stdout.decode("utf-8", errors="replace")[-3000:])
    print(stderr.decode("utf-8", errors="replace")[-1000:])
    sys.exit(code)


if __name__ == "__main__":
    main()
