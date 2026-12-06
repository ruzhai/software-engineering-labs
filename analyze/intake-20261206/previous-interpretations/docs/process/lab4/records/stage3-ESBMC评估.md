# 阶段 3：ESBMC 可行性评估与回退

- 日期：2026-12-06
- 目标：确认 ESBMC 能否分析本项目；若不能，按计划回退到“Pylint + Bandit + LLM”组合，并留下可核对证据。

## 1. 检查结果

| 检查 | 命令 | 结果 |
|---|---|---|
| Windows 侧 | `python -c "import shutil; print(shutil.which('esbmc'))"` | `None` |
| WSL Ubuntu | `wsl -d Ubuntu -- bash -lc 'command -v esbmc'` | 无输出（未安装） |
| WSL Python | `python3 -V` | Python 3.12.3 |
| 发行版包 | `apt-cache policy esbmc` | 无候选包 |

WSL 启动时出现 localhost 代理提示，不影响命令执行；Ubuntu 发行版本身可用。

## 2. 为什么没有继续安装 ESBMC

1. 本项目是纯 Python（3.12），没有 C/C++ 入口；ESBMC 的稳定前端面向 C/C++（以及 Java/Solidity 等），Python 前端不是本项目可依赖的稳定能力。
2. 即使安装 ESBMC，也需要为 22 张表、Tkinter、SQLite 回调建立手工 harness；这与“软件分析”阶段的时间预算不匹配，且无法覆盖真实的 SQL/事务语义。
3. 课程允许在工具不适用时回退到第二种静态工具；本项目已经有 Pylint、Bandit 两条独立静态路线，再加 LLM 语义审计。

## 3. 回退方案

| 路线 | 作用 | 证据 |
|---|---|---|
| Pylint | 语法/风格/部分逻辑模式 | `analyze/Pylint/raw/` |
| Bandit | 安全规则（断言、SQL 拼接、异常吞掉、硬编码口令） | `analyze/Bandit/raw/` |
| LLM 语义审计 | 边界校验、事务/库存语义、权限路径 | `analyze/LLM/` |

三条路线在阶段 2 已全部跑通，TP/FP 见对应 JSON。阶段 4 会用注入缺陷检验它们的检出能力，形成“缺陷 × 工具”矩阵；这比强行用不适用的 ESBMC 更能说明工具边界。

## 4. 结论

ESBMC 在本项目不适用，记录为“已评估、未采用”，不伪造运行结果。后续分析以 Pylint、Bandit、LLM 为主；动态测试、覆盖率与模糊测试在阶段 5–7 补齐。
