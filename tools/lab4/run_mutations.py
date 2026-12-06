"""Replay planted defects against an isolated baseline and verify the expected failure."""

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
from xml.etree import ElementTree as ET

from common import add_root_args, materialize_baseline, resolve_evidence_root, resolve_project_root

BASELINE = "7f15722c7163fc6c275d9675a599d22b6674dbc6"
CASES = [
    (
        "INJ-05",
        "src/hotel/m04_inventory/service.py",
        "test_inventory_query_uses_requested_date",
        "assert",
    ),
    ("INJ-01", "src/hotel/m04_inventory/repository.py", "test_stock_boundary", "assert"),
    (
        "INJ-02",
        "src/hotel/m09_audit/repository.py",
        "test_audit_filter_is_data_not_sql",
        "Incorrect number of bindings supplied",
    ),
    (
        "INJ-03",
        "src/hotel/m09_audit/service.py",
        "test_missing_deletion_is_business_error",
        "AttributeError",
    ),
    (
        "INJ-04",
        "src/hotel/m10_notify/service.py",
        "test_foreign_store_notification_is_denied",
        "DID NOT RAISE",
    ),
]


def run(command, cwd, output, timeout=180):
    started = time.monotonic()
    result = subprocess.run(
        command, cwd=cwd, capture_output=True, timeout=timeout, encoding="utf-8", errors="replace"
    )
    output.with_suffix(".stdout.txt").write_text(result.stdout, encoding="utf-8")
    output.with_suffix(".stderr.txt").write_text(result.stderr, encoding="utf-8")
    return {
        "command": command,
        "exit_code": result.returncode,
        "seconds": round(time.monotonic() - started, 3),
    }


def junit_case(path: Path, target: str) -> dict:
    root = ET.parse(path).getroot()
    cases = [case for case in root.iter("testcase") if case.get("name") == target]
    failures = [node for case in cases for node in case.findall("failure")]
    errors = [node for case in cases for node in case.findall("error")]
    skipped = [node for case in cases for node in case.findall("skipped")]
    text = "\n".join(
        (node.get("message") or "") + "\n" + (node.text or "") for node in failures + errors
    )
    return {
        "target_found": len(cases) == 1,
        "tests": len(cases),
        "failures": len(failures),
        "errors": len(errors),
        "skipped": len(skipped),
        "failure_text": text[:8000],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    add_root_args(parser)
    parser.add_argument("--out", default="recheck-20261206/mutations")
    parser.add_argument(
        "--probe-missing-test",
        action="store_true",
        help="Run a nonexistent test node and verify it is reported as an execution error.",
    )
    args = parser.parse_args()
    project_root = resolve_project_root(args.project_root)
    evidence_root = resolve_evidence_root(args.evidence_root, project_root)
    out = evidence_root / args.out
    out.mkdir(parents=True, exist_ok=True)
    summary = []
    all_verified = True

    with tempfile.TemporaryDirectory(prefix="lab4-mutations-") as temp:
        baseline_dir = Path(temp) / "baseline"
        identity = materialize_baseline(
            baseline_dir, project_root, BASELINE, args.baseline_archive, paths=("src", "tests")
        )
        if not (baseline_dir / "pyproject.toml").exists():
            shutil.copy2(project_root / "pyproject.toml", baseline_dir / "pyproject.toml")

        if args.probe_missing_test:
            probe = "test_node_that_does_not_exist"
            command = [
                sys.executable,
                "-m",
                "pytest",
                f"tests/test_lab4_injection_guards.py::{probe}",
                "-ra",
                "--tb=short",
                "--junitxml=" + str(out / "probe-missing.xml"),
            ]
            result = run(command, baseline_dir, out / "probe-missing")
            parsed = junit_case(out / "probe-missing.xml", probe)
            ok = result["exit_code"] != 0 and not parsed["target_found"]
            payload = {
                "probe": probe,
                "run": result,
                "junit": parsed,
                "verdict": "execution_error" if ok else "silently_accepted",
            }
            (out / "probe-missing.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(json.dumps(payload, indent=2), flush=True)
            return 0 if ok else 1

        for case_id, filename, test, expected_text in CASES:
            case_dir = Path(temp) / case_id
            shutil.copytree(baseline_dir, case_dir)
            shutil.copy2(
                project_root / "tests/test_lab4_injection_guards.py",
                case_dir / "tests/test_lab4_injection_guards.py",
            )
            record = {
                "id": case_id,
                "file": filename,
                "test": test,
                "expected_failure_contains": expected_text,
                "baseline": identity,
            }
            try:
                baseline_cmd = [
                    sys.executable,
                    "-m",
                    "pytest",
                    f"tests/test_lab4_injection_guards.py::{test}",
                    "-ra",
                    "--tb=short",
                    "--junitxml=" + str(out / (case_id + "-baseline.xml")),
                ]
                record["baseline_run"] = run(baseline_cmd, case_dir, out / (case_id + "-baseline"))
                baseline_xml = junit_case(out / (case_id + "-baseline.xml"), test)
                record["baseline_junit"] = baseline_xml
                if not baseline_xml["target_found"]:
                    raise RuntimeError(f"baseline target test not found in JUnit: {test}")
                baseline_ok = (
                    baseline_xml["target_found"]
                    and baseline_xml["tests"] == 1
                    and baseline_xml["failures"] == 0
                    and baseline_xml["errors"] == 0
                    and baseline_xml["skipped"] == 0
                    and record["baseline_run"]["exit_code"] == 0
                )

                if case_id == "INJ-05":
                    mutant = out / "INJ-05-source.py"
                    original = (case_dir / filename).read_text(encoding="utf-8")
                    changed = original.replace(
                        "return self.ensure_row(conn, room_type_id, on_date)",
                        "return self.ensure_row(conn, room_type_id, unknown_date)",
                        1,
                    )
                    if changed == original:
                        raise RuntimeError("INJ-05 mutation anchor not found")
                    mutant.write_text(changed, encoding="utf-8")
                else:
                    mutant = evidence_root / "intake-20261206/modified-source" / filename
                shutil.copy2(mutant, case_dir / filename)
                record["mutant_sha256"] = hashlib.sha256(mutant.read_bytes()).hexdigest()

                mutant_cmd = [
                    sys.executable,
                    "-m",
                    "pytest",
                    f"tests/test_lab4_injection_guards.py::{test}",
                    "-ra",
                    "--tb=short",
                    "--junitxml=" + str(out / (case_id + ".xml")),
                ]
                record["mutant_run"] = run(mutant_cmd, case_dir, out / (case_id + "-pytest"))
                mutant_xml = junit_case(out / (case_id + ".xml"), test)
                record["mutant_junit"] = mutant_xml
                if not mutant_xml["target_found"]:
                    raise RuntimeError(f"mutant target test not found in JUnit: {test}")
                mutant_ok = (
                    mutant_xml["target_found"]
                    and mutant_xml["tests"] == 1
                    and mutant_xml["failures"] == 1
                    and mutant_xml["errors"] == 0
                    and mutant_xml["skipped"] == 0
                    and record["mutant_run"]["exit_code"] == 1
                    and expected_text in mutant_xml["failure_text"]
                )
                if not baseline_ok:
                    record["status"] = "baseline_not_green"
                elif not mutant_ok:
                    record["status"] = "unexpected_mutant_result"
                else:
                    record["status"] = "verified"
                all_verified = all_verified and record["status"] == "verified"

                record["pylint"] = run(
                    [
                        sys.executable,
                        "-m",
                        "pylint",
                        filename,
                        "--rcfile=" + str(project_root / "pyproject.toml"),
                        "-f",
                        "json",
                    ],
                    case_dir,
                    out / (case_id + "-pylint"),
                )
                record["bandit"] = run(
                    [sys.executable, "-m", "bandit", filename, "-f", "json"],
                    case_dir,
                    out / (case_id + "-bandit"),
                )
            except Exception as exc:  # infrastructure errors must fail the experiment
                record["status"] = "infrastructure_error"
                record["error"] = f"{type(exc).__name__}: {exc}"
                all_verified = False
            summary.append(record)
            print(case_id, record["status"], flush=True)

    (out / "summary.json").write_text(
        json.dumps(
            {"baseline": identity, "cases": summary, "all_verified": all_verified}, indent=2
        ),
        encoding="utf-8",
    )
    print(f"all_verified={all_verified}", flush=True)
    return 0 if all_verified else 1


if __name__ == "__main__":
    raise SystemExit(main())
