"""每个 Tk 场景在独立进程执行，隔离长期业务测试进程的解释器状态。

场景定义在 _ui_scenarios.py；不重试、不跳过，任一子进程失败都使本测试失败。
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree

import pytest

CODE_ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = "tests/_ui_scenarios.py"


def _run_pytest(*arguments: str) -> subprocess.CompletedProcess:
    environment = dict(os.environ)
    environment["PYTHONIOENCODING"] = "utf-8"
    environment.pop("PYTEST_CURRENT_TEST", None)
    return subprocess.run(
        [sys.executable, "-m", "pytest", *arguments],
        cwd=CODE_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )


def _scenario_ids() -> list[str]:
    result = _run_pytest("-o", "addopts=", "--collect-only", "-q", SCENARIOS)
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)
    cases = [
        line.strip() for line in result.stdout.splitlines() if line.startswith(SCENARIOS + "::")
    ]
    if not cases:
        raise RuntimeError("未收集到任何界面场景，拒绝将空测试集视为通过")
    return cases


@pytest.mark.parametrize("scenario", _scenario_ids())
def test_ui_scenario_in_fresh_process(scenario: str, tmp_path: Path) -> None:
    result_file = tmp_path / "ui-result.xml"
    result = _run_pytest("-ra", "--tb=short", f"--junitxml={result_file}", scenario)
    assert result.returncode == 0, result.stdout + result.stderr
    suites = list(ElementTree.parse(result_file).getroot().iter("testsuite"))
    assert sum(int(suite.get("tests", "0")) for suite in suites) == 1
    assert all(
        suite.get(key) == "0" for suite in suites for key in ("failures", "errors", "skipped")
    ), (result.stdout + result.stderr)
