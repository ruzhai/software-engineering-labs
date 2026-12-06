"""Run a command and preserve output, exit status, timestamps and input hashes."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata

from common import add_root_args, resolve_evidence_root, resolve_project_root


def file_hashes(root: Path, patterns: tuple[str, ...]) -> dict[str, str]:
    hashes = {}
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                key = path.relative_to(root).as_posix()
                hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def package_versions() -> dict[str, str]:
    versions = {}
    for name in ("pytest", "coverage", "pylint", "bandit", "atheris"):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = "not-installed"
    return versions


def git_identity(project_root: Path) -> dict:
    try:
        head = subprocess.check_output(
            ["git", "-C", str(project_root), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        status = subprocess.check_output(
            ["git", "-C", str(project_root), "status", "--short"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return {"head": head, "dirty": bool(status), "status": status.splitlines()}
    except (OSError, subprocess.CalledProcessError):
        return {"head": None, "dirty": None, "status": ["no Git history"]}


def terminate_tree(process: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        process.kill()


def run_with_timeout(command, cwd, env, timeout):
    kwargs = {
        "cwd": cwd,
        "env": env,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(command, **kwargs)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        return stdout, stderr, process.returncode
    except subprocess.TimeoutExpired:
        terminate_tree(process)
        try:
            stdout, stderr = process.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate()
        return stdout or b"", (stderr or b"") + b"\nEVIDENCE RUNNER TIMEOUT\n", 124


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    add_root_args(parser)
    parser.add_argument("--out", required=True)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    project_root = resolve_project_root(args.project_root)
    evidence_root = resolve_evidence_root(args.evidence_root, project_root)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    out = evidence_root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "command": command,
        "cwd": str(project_root),
        "project_root": str(project_root),
        "evidence_root": str(evidence_root),
        "started": datetime.now(timezone.utc).isoformat(),
        **git_identity(project_root),
        "python": sys.version,
        "python_executable": sys.executable,
        "packages": package_versions(),
        "source_sha256": file_hashes(project_root / "src", ("**/*.py",)),
        "tests_sha256": file_hashes(project_root / "tests", ("**/*.py",)),
        "tools_sha256": file_hashes(project_root / "tools/lab4", ("**/*.py",)),
        "config_sha256": file_hashes(
            project_root,
            ("pyproject.toml", ".github/workflows/*.yml", ".github/workflows/*.yaml"),
        ),
    }
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    start = time.monotonic()
    stdout, stderr, code = run_with_timeout(command, project_root, env, args.timeout)
    out.with_suffix(".stdout.txt").write_bytes(stdout)
    out.with_suffix(".stderr.txt").write_bytes(stderr)
    metadata.update(
        exit_code=code,
        seconds=round(time.monotonic() - start, 3),
        finished=datetime.now(timezone.utc).isoformat(),
    )
    out.with_suffix(".meta.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"{out}: exit={code}, seconds={metadata['seconds']}", flush=True)
    print(stdout.decode("utf-8", errors="replace")[-3000:])
    print(stderr.decode("utf-8", errors="replace")[-1000:])
    sys.exit(code)


if __name__ == "__main__":
    main()
