"""Shared path and baseline helpers for Lab4 evidence tools."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import tarfile
from typing import Iterable


def _project_candidates() -> Iterable[Path]:
    here = Path(__file__).resolve()
    yield Path.cwd()
    yield here.parents[2]
    yield here.parents[2] / "project"
    yield here.parents[3] / "project"
    yield here.parents[3]


def _looks_like_project(path: Path) -> bool:
    return (path / "src" / "hotel").is_dir() and (path / "pyproject.toml").is_file()


def resolve_project_root(explicit: str | Path | None = None) -> Path:
    if explicit:
        root = Path(explicit).resolve()
        if not _looks_like_project(root):
            raise SystemExit(f"not a project root: {root}")
        return root
    env = os.environ.get("LAB4_PROJECT_ROOT")
    if env:
        root = Path(env).resolve()
        if not _looks_like_project(root):
            raise SystemExit(f"LAB4_PROJECT_ROOT is not a project root: {root}")
        return root
    for candidate in _project_candidates():
        candidate = candidate.resolve()
        if _looks_like_project(candidate):
            return candidate
    raise SystemExit("cannot locate project root; pass --project-root or set LAB4_PROJECT_ROOT")


def resolve_evidence_root(
    explicit: str | Path | None = None, project_root: Path | None = None
) -> Path:
    if explicit:
        return Path(explicit).resolve()
    env = os.environ.get("LAB4_EVIDENCE_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve()
    candidates = [Path.cwd() / "analyze", here.parents[2] / "analyze", here.parents[3] / "analyze"]
    if project_root is not None:
        candidates.append(project_root.parent / "analyze")
        candidates.append(project_root / "analyze")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate.resolve()
    return (Path.cwd() / "analyze").resolve()


def add_root_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-root", help="project root containing src/ and pyproject.toml")
    parser.add_argument("--evidence-root", help="root of analyze/ evidence directory")
    parser.add_argument("--baseline-archive", help="baseline source archive instead of Git history")


def baseline_identity(
    project_root: Path, baseline_commit: str, baseline_archive: str | Path | None
) -> dict:
    if baseline_archive:
        archive = Path(baseline_archive).resolve()
        if not archive.is_file():
            raise SystemExit(f"baseline archive not found: {archive}")
        import hashlib

        return {
            "baseline_kind": "archive",
            "baseline_archive": str(archive),
            "baseline_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "baseline_commit": baseline_commit,
        }
    try:
        commit = subprocess_check_output(
            ["git", "-C", str(project_root), "rev-parse", baseline_commit]
        )
    except Exception as exc:
        raise SystemExit(
            "baseline requires Git history or --baseline-archive; " f"git lookup failed: {exc}"
        ) from exc
    return {"baseline_kind": "git", "baseline_commit": commit}


def subprocess_check_output(command: list[str]) -> str:
    import subprocess

    return subprocess.check_output(command, text=True).strip()


def materialize_baseline(
    destination: Path,
    project_root: Path,
    baseline_commit: str,
    baseline_archive: str | Path | None,
    paths: tuple[str, ...] = ("src", "tests"),
) -> dict:
    destination.mkdir(parents=True, exist_ok=True)
    identity = baseline_identity(project_root, baseline_commit, baseline_archive)
    if baseline_archive:
        archive = Path(baseline_archive).resolve()
        with tarfile.open(archive, "r:*") as bundle:
            bundle.extractall(destination, filter="data")
        return identity

    import subprocess

    for folder in paths:
        files = subprocess.check_output(
            [
                "git",
                "-C",
                str(project_root),
                "ls-tree",
                "-r",
                "--name-only",
                baseline_commit,
                "--",
                folder,
            ],
            text=True,
        ).splitlines()
        for filename in files:
            target = destination / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(
                subprocess.check_output(
                    ["git", "-C", str(project_root), "show", f"{baseline_commit}:{filename}"]
                )
            )
    return identity
