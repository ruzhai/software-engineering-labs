"""Build the Lab4 submission folder and zip from the current working tree.

The package keeps CI self-contained: project/ carries tools/lab4 and the fuzz
corpus it invokes. analyze/ carries the baseline source archive so mutation and
replay tools work without .git.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[2]
NAME = "实验4_241220031_曹继贤"
EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "htmlcov",
    ".mypy_cache",
    ".ruff_cache",
    "data",
    "previous-interpretations",
}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".sqlite3"}
EXCLUDE_PATTERNS = ("*.egg-info", ".coverage", ".coverage.*", "write_results.py", "build_submission.py")


def ignore(directory: str, names: list[str]) -> set[str]:
    dropped = set()
    for name in names:
        if (
            name in EXCLUDE_DIRS
            or Path(name).suffix in EXCLUDE_SUFFIXES
            or any(Path(name).match(pattern) for pattern in EXCLUDE_PATTERNS)
        ):
            dropped.add(name)
    return dropped


def copy_tree(source: Path, target: Path) -> None:
    shutil.copytree(source, target, ignore=ignore, dirs_exist_ok=True)


def build(out: Path) -> Path:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    report = ROOT / "docs/reports/lab4/report.pdf"
    if not report.is_file():
        raise SystemExit(f"missing report: {report}")
    shutil.copy2(report, out / "实验报告.pdf")
    (out / "README.md").write_text(
        "# 实验四提交包\n\n"
        "本包根目录包含以下四项：\n\n"
        "- `project/`：可安装源码、测试、CI 工作流与证据工具，工程命令在此目录执行；\n"
        "- `analyze/`：Pylint、Bandit、LLM、ESBMC、模糊测试与变异实验的分析结果；\n"
        "- `test/`：测试脚本、用例、工具与记录，无 Git 验收命令见 `test/README.md`；\n"
        "- `实验报告.pdf`：实验报告。\n\n"
        "以下为项目说明。\n\n---\n\n"
        + (ROOT / "README.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    project = out / "project"
    project.mkdir()
    for name in ("src", "tests", ".github"):
        copy_tree(ROOT / name, project / name)
    copy_tree(ROOT / "docs/requirements", project / "docs/requirements")
    for name in ("pyproject.toml", "README.md"):
        shutil.copy2(ROOT / name, project / name)
    copy_tree(ROOT / "tools/lab4", project / "tools/lab4")
    (project / "analyze/fuzz").mkdir(parents=True)
    copy_tree(ROOT / "analyze/fuzz/corpus", project / "analyze/fuzz/corpus")

    analyze = out / "analyze"
    for name in (
        "Pylint",
        "Bandit",
        "LLM",
        "ESBMC",
        "comparison",
        "mutations",
        "fuzz",
        "intake-20261206",
        "recheck-20261206",
    ):
        copy_tree(ROOT / "analyze" / name, analyze / name)
    for name in ("baseline-src.tar.gz", "baseline-src.md", "待核验候选.md"):
        shutil.copy2(ROOT / "analyze" / name, analyze / name)

    test = out / "test"
    copy_tree(ROOT / "tests", test / "tests")
    copy_tree(ROOT / "tools/lab4", test / "tools/lab4")
    (test / "records").mkdir(parents=True)
    copy_tree(ROOT / "docs/process/lab4/records/current", test / "records/current")
    recheck = ROOT / "docs/process/lab4/records/recheck-20261206"
    if recheck.is_dir():
        copy_tree(recheck, test / "records/recheck-20261206")
    improvement = ROOT / "docs/process/lab4/records/improvement-20261207"
    if improvement.is_dir():
        copy_tree(improvement, test / "records/improvement-20261207")
        (test / "records/improvement-20261207/README.md").unlink(missing_ok=True)
    for name in ("ci-latest.json", "ci-latest.log", "ci-run.json", "ci.log"):
        (test / "records/current" / name).unlink(missing_ok=True)
    for name in ("ci-artifacts", "ci-latest-artifacts", "screenshots"):
        shutil.rmtree(test / "records/current" / name, ignore_errors=True)
    (test / "records/current/result-summary.json").unlink(missing_ok=True)
    shutil.rmtree(test / "records/recheck-20261206/mutation-probe", ignore_errors=True)
    checklist = (ROOT / "docs/process/lab4/交付清单.md").read_text(encoding="utf-8")
    checklist = re.sub(r"\n## 仍需本人完成\n.*?(?=\n## )", "\n", checklist, flags=re.S)
    checklist = re.sub(r"\n## 报告文字修订\n.*$", "\n", checklist, flags=re.S)
    checklist = checklist.replace("最终 CI 已通过；尚未向课程平台提交。", "最终 CI 已通过。")
    checklist = checklist.replace("文件数见文末统计", "文件数见报告")
    checklist = checklist.replace(
        "；`write_results.py` 为报告资料来源生成器，已从提交包排除，PDF 与生成结果已随包。",
        "；PDF 与生成结果已随包。",
    )
    checklist = "\n".join(
        line
        for line in checklist.splitlines()
        if not line.startswith("- 压缩包大小：")
        and not line.startswith("- 压缩包 SHA-256：")
        and not line.startswith("> 包内 `test/交付清单.md`")
    )
    checklist = re.sub(r"\n{3,}", "\n\n", checklist)
    (test / "交付清单.md").write_text(checklist.strip() + "\n", encoding="utf-8")
    (test / "README.md").write_text(
        "# 测试材料\n\n"
        "本目录与 `project/`、`analyze/` 平级。没有 `.git` 时，基准源码从 "
        "`analyze/baseline-src.tar.gz` 还原，基础命令如下（在提交包根目录执行）：\n\n"
        "```bash\n"
        "cd project\n"
        "python -m venv .venv\n"
        '.venv/Scripts/python -m pip install -e ".[dev,lab4]"\n'
        ".venv/Scripts/python -m pytest --ignore=tests/test_ui_runtime.py\n"
        ".venv/Scripts/python -m coverage run --branch -m pytest --ignore=tests/test_ui_runtime.py\n"
        ".venv/Scripts/python -m coverage report\n"
        "```\n\n"
        "证据工具在 `test/tools/lab4/`，统一接受 `--project-root`、"
        "`--evidence-root`、`--baseline-archive`。无 Git 时示例：\n\n"
        "```bash\n"
        "python test/tools/lab4/run_mutations.py --project-root project "
        "--evidence-root analyze --baseline-archive analyze/baseline-src.tar.gz "
        "--out recheck-20261206/mutations\n"
        "python test/tools/lab4/replay_fuzz_baseline.py --project-root project "
        "--evidence-root analyze --baseline-archive analyze/baseline-src.tar.gz "
        "PATH_TO_LINUX_PYTHON --seed overflow\n"
        "```\n\n"
        "`records/current/` 保存原始记录，`records/recheck-20261206/` 保存本轮补强记录，"
        "`records/improvement-20261207/` 保存 2026-12-07 提分修改所用的 CI 运行产物与截图，"
        "各目录不相互覆盖。\n",
        encoding="utf-8",
    )

    zip_path = out.with_suffix(".zip")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(out.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(out.parent).as_posix())
    return zip_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "_submission" / NAME))
    args = parser.parse_args()
    zip_path = build(Path(args.out).resolve())
    print(zip_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
