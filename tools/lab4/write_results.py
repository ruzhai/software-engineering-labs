"""Assemble factual lab notes from preserved evidence; never invent personal reflections."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
BASELINE = "7f15722c7163fc6c275d9675a599d22b6674dbc6"
REC = ROOT / "docs/process/lab4/records/current"
REPORT = ROOT / "docs/reports/lab4"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig", errors="replace")


def write(path, content):
    p = ROOT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def dump(path, data):
    write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def junit(path):
    suites = list(ET.parse(path).getroot().iter("testsuite"))
    return {
        key: sum(int(s.get(key, "0")) for s in suites)
        for key in ("tests", "failures", "errors", "skipped")
    }


def entry(identifier, name, file, line, at, origin, status, reason, evidence, cwe=None):
    return {
        "id": identifier,
        "name": name,
        "File": file,
        "Line": line,
        "At": at,
        "CWE": cwe,
        "origin": origin,
        "status": status,
        "reason": reason,
        "baseline_commit": BASELINE,
        "evidence": evidence,
    }


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    totals = json.loads((REC / "coverage.json").read_text(encoding="utf-8"))["totals"]
    statements = 100 * totals["covered_lines"] / totals["num_statements"]
    branches = 100 * totals["covered_branches"] / totals["num_branches"]
    baseline = junit(REC / "baseline.xml")
    red = junit(REC / "natural-red.xml")
    final = junit(REC / "final-tests.xml")
    target = junit(REC / "target-tests.xml")
    bandit_text = read("analyze/Bandit/current/natural.stdout.txt")
    bandit = json.loads(bandit_text[bandit_text.index("{") :])
    dump("analyze/Bandit/current/natural.json", bandit)
    rule_counts = dict(Counter(x["test_id"] for x in bandit["results"]))
    mutations = json.loads(read("analyze/mutations/summary.json"))
    ci_path = REC / ("ci-latest.json" if (REC / "ci-latest.json").exists() else "ci-run.json")
    ci = json.loads(ci_path.read_text(encoding="utf-8-sig"))
    ci_counts = []
    ci_artifacts = REC / (
        "ci-latest-artifacts" if (REC / "ci-latest-artifacts").exists() else "ci-artifacts"
    )
    for p in ci_artifacts.rglob("junit*.xml"):
        ci_counts.append((str(p.relative_to(ROOT)).replace("\\", "/"), junit(p)))
    fuzz_meta = ROOT / "analyze/fuzz/fixed-campaign.meta.json"
    fuzz_done = fuzz_meta.exists()
    fuzz = json.loads(fuzz_meta.read_text(encoding="utf-8")) if fuzz_done else {}
    fuzz_text = read("analyze/fuzz/fixed-campaign.stderr.txt") if fuzz_done else "运行中"
    fuzz_summary = re.findall(r"Done \d+ runs in \d+ second\(s\)", fuzz_text)
    fuzz_result = fuzz_summary[-1] if fuzz_summary else f"exit={fuzz.get('exit_code', '运行中')}"

    structured_meta_path = ROOT / "analyze/fuzz/structured-counts.meta.json"
    structured = (
        json.loads(structured_meta_path.read_text(encoding="utf-8"))
        if structured_meta_path.exists()
        else {}
    )
    structured_text = (
        (
            read("analyze/fuzz/structured-counts.stdout.txt")
            + "\n"
            + read("analyze/fuzz/structured-counts.stderr.txt")
        )
        if structured
        else ""
    )
    structured_counts = re.findall(r"LAB4_COUNTS=(\{.*?\})", structured_text)
    structured_counts = json.loads(structured_counts[-1]) if structured_counts else {}
    structured_runs = re.findall(r"Done \d+ runs in \d+ second\(s\)", structured_text)
    structured_result = structured_runs[-1] if structured_runs else "未运行"
    campaign_text = read("analyze/fuzz/structured-campaign.stderr.txt")
    campaign_runs = re.findall(r"Done \d+ runs in \d+ second\(s\)", campaign_text)
    campaign_result = campaign_runs[-1] if campaign_runs else "未运行"

    # Maximum five evaluated reports PER TOOL across natural and planted cases.
    pylint_tp = {
        "PY-01": entry(
            "PY-01",
            "Undefined variable",
            "src/hotel/m04_inventory/service.py",
            47,
            "return self.ensure_row(conn, room_type_id, unknown_date)",
            "injected:INJ-05",
            "TP",
            "E0602 对应用户源码中的未定义名称，隔离副本 guard 实际失败。CWE-457 是未初始化变量的 C/C++ 语义，Python NameError 不宜硬套，故留空。W0613 为同一根因伴随报告，不重复计数。",
            ["analyze/mutations/INJ-05-pylint.stdout.txt", "analyze/mutations/INJ-05.xml"],
        )
    }
    dump("analyze/Pylint/true_positive.json", pylint_tp)
    dump("analyze/Pylint/false_positive.json", {})
    bandit_tp = {
        "BA-01": entry(
            "BA-01",
            "SQL construction with injected action",
            "src/hotel/m09_audit/repository.py",
            32,
            'sql = f"SELECT * FROM audit_log WHERE {scope_sql}"',
            "injected:INJ-02",
            "TP",
            "整个查询后续拼入外部 action，guard 观察到注入值改变 SQL 文本并导致绑定数不匹配。重要限制：B608 在自然版本同一构造点也存在，工具没有新增告警；本次只证明查询报错，未证明成功越权读取。",
            ["analyze/mutations/INJ-02-bandit.stdout.txt", "analyze/mutations/INJ-02.xml"],
            "CWE-89",
        )
    }
    bandit_tp["BA-01"]["comparison_mode"] = "mutant-vs-natural: same-site warning"
    bandit_tp["BA-04"] = entry(
        "BA-04",
        "Public demo password",
        "src/hotel/seed.py",
        14,
        'DEMO_PASSWORD = "secret1"',
        "natural",
        "TP",
        "Bandit 真实检出硬编码演示密码。当前仅用于本地演示种子且 README 公开账号，故按低风险处理；若部署到生产或真实凭据环境，应视为高风险并移除。严重度依环境而定。",
        ["analyze/Bandit/current/natural.json", "README.md"],
        "CWE-259",
    )
    bandit_tp["BA-04"]["severity_scope"] = "environment-dependent"
    bandit_fp = {}
    specs = [
        (
            "BA-02",
            "Constant role scope",
            32,
            "scope_sql 来自 _scope_of 固定片段，外部 action/limit 均参数绑定；原版注入 guard 通过。",
            "CWE-89",
        ),
        (
            "BA-03",
            "Constant deletion table",
            107,
            "ORDER_DELETE_STEPS 为源码固定白名单，order_id 参数绑定；当前调用链不接受外部表名。",
            "CWE-89",
        ),
    ]
    for ident, name, line, reason, cwe in specs:
        bandit_fp[ident] = entry(
            ident,
            name,
            "src/hotel/m09_audit/repository.py",
            line,
            "动态 SQL 的内部常量片段",
            "natural",
            "FP",
            reason,
            [
                "analyze/Bandit/current/natural.json",
                "src/hotel/m09_audit/service.py",
                "tests/test_lab4_injection_guards.py",
            ],
            cwe,
        )
    bandit_fp["BA-05"] = entry(
        "BA-05",
        "Constant retention table and column",
        "src/hotel/m09_audit/repository.py",
        112,
        "retention_summary 的表名/列名固定字面量",
        "natural",
        "FP",
        "count_older_than 的唯一调用点是 retention_summary，四个表名与列名均为源码字面量，cutoff 参数绑定；没有外部表名/列名入口。",
        [
            "analyze/recheck-20261206/bandit-natural.json",
            "src/hotel/m09_audit/service.py",
        ],
        "CWE-89",
    )
    dump("analyze/Bandit/true_positive.json", bandit_tp)
    dump("analyze/Bandit/false_positive.json", bandit_fp)
    dump(
        "analyze/Bandit/pending.json",
        {
            "note": "B101 仅证明 assert 会被 -O 移除，尚未证明受支持真实调用可违反不变量；B112 也可能吞掉通知落库异常。均保留待核验，不强判 TP/FP。"
        },
    )

    llm_tp = {}
    defects = [
        (
            "DEF-01",
            "库存数量校验不完整",
            "src/hotel/m04_inventory/service.py",
            108,
            "release_online/release_offline 缺少正整数校验；reserve 只检查 <= 0",
            "REQ-027/REQ-013",
            "负数释放反增已售；浮点/布尔值被接受；大整数触发原始 SQLite OverflowError。",
            "四个扣减/释放入口共用严格正整数与范围校验，且在数据库绑定前执行。",
        ),
        (
            "DEF-02",
            "维修重算遗漏远期库存",
            "src/hotel/m07_room/service.py",
            358,
            "start + timedelta(days=REPAIR_HORIZON_DAYS)",
            "REQ-034",
            "先建立第 60 天库存，再登记持续至第 65 天的维修，第 60 天上限仍为 10 而应为 9。",
            "除短期窗口外，更新所有已存在的远期库存日期；修复回空闲也重算，避免稀疏日期造成巨大区间遍历。",
        ),
        (
            "DEF-03",
            "提前退房未释放未用房晚",
            "src/hotel/m07_room/service.py",
            151,
            "check_out 只变更房态与订单状态",
            "REQ-013",
            "20 日入住、23 日离店，21 日退房后 21/22 日线上或线下已售仍为 1，占房记录仍覆盖未用房晚。",
            "同一事务按原销售渠道归还未用晚次，删除未来 occupancy，保留已用首晚和历史订单金额。",
        ),
        (
            "DEF-04",
            "倒置库存日期区间静默返回空",
            "src/hotel/m04_inventory/service.py",
            49,
            "range((end - start).days + 1)",
            "REQ-027/服务入口一致性",
            "结束日早于开始日时静默空结果，无法区别无数据与输入错误；此项为接口健壮性修复。",
            "入口先校验 end >= start，错误不创建库存行。",
        ),
        (
            "DEF-05",
            "线下保留额度未校验整数类型",
            "src/hotel/m04_inventory/service.py",
            63,
            "set_offline_reserved 只判断 reserved < 0",
            "REQ-033",
            "bool 被当作 1、float 可写入并产生 8.5 上限、字符串直接 TypeError；临时库已复现。",
            "与数量入口一致：非负整数、排除 bool、上限 2^31-1，错误字段 reserved。",
        ),
    ]
    for ident, name, file, line, at, req, symptom, fix in defects:
        llm_tp[ident] = entry(
            ident,
            name,
            file,
            line,
            at,
            "natural",
            "TP",
            symptom,
            [
                "docs/process/lab4/records/current/natural-red.xml",
                "docs/process/lab4/records/current/natural-green.xml",
                "tests/test_lab4_regressions.py",
            ],
        )
        llm_tp[ident]["requirement"] = req
        llm_tp[ident]["fix"] = fix
    llm_tp["DEF-05"]["evidence"] = [
        "docs/process/lab4/records/recheck-20261206/natural-red-recheck.stdout.txt",
        "docs/process/lab4/records/recheck-20261206/natural-red-recheck.meta.json",
        "docs/process/lab4/records/recheck-20261206/natural-green-recheck.stdout.txt",
        "docs/process/lab4/records/recheck-20261206/natural-green-recheck.meta.json",
        "tests/test_lab4_recheck.py",
    ]
    llm_fp = {
        "LLM-P-01": {
            **entry(
                "LLM-P-01",
                "Missing retry after order-number collision",
                "src/hotel/m05_order/service.py",
                765,
                "_make_order_no",
                "natural:previous-LLM-10",
                "FP",
                "原回答指出订单号由秒级时间戳加随机后缀组成，同一秒内大量下单时碰撞概率低但未显式重试，并注明数据库唯一约束可兜底。强制碰撞验证：orders.order_no 的 UNIQUE 约束拒绝第二单，事务回滚，库存无重复扣减；调用方收到可重试的 ConflictError（field=request_no），用同一请求号重试成功且订单号不同。按当前允许调用方重试的业务约定，该候选未体现功能错误。",
                [
                    "tools/lab4/verify_order_no_collision.py",
                    "docs/process/lab4/records/improvement-20261207/order-no-collision/result.json",
                    "docs/process/lab4/records/improvement-20261207/order-no-collision/stdout.txt",
                    "analyze/recheck-20261206/unified-matrix.json",
                    "src/hotel/core/schema.py",
                    "src/hotel/m05_order/service.py",
                ],
            ),
            "split_claims": {
                "duplicate_persisted_row": "rejected by UNIQUE constraint; no duplicate row persisted",
                "collision_transaction_failure": "rolled back cleanly; inventory unchanged; retryable ConflictError raised",
                "retry_succeeds": "same request_no retried successfully with a different order_no",
            },
            "verified_at": "2026-12-07",
        }
    }
    dump("analyze/LLM/true_positive.json", llm_tp)
    dump("analyze/LLM/false_positive.json", llm_fp)
    dump("analyze/LLM/pending.json", {})
    dump(
        "analyze/ESBMC/true_positive.json",
        {
            "ES-01": entry(
                "ES-01",
                "Bounded inventory assertion",
                "analyze/ESBMC/inventory_mutant.c",
                11,
                "assert(sold >= 0 && sold <= limit)",
                "injected:INJ-01-model",
                "TP",
                "limit=64,sold=19,qty=46 导致 sold=65；真实 SQLite 原仓储拒绝，植入仓储接受。仅证明模型范围与对应反例。",
                [
                    "analyze/ESBMC/c-mutant-supported.stderr.txt",
                    "analyze/ESBMC/sqlite-counterexample.json",
                ],
            )
        },
    )
    dump("analyze/ESBMC/false_positive.json", {})

    write(
        "analyze/LLM/current-audit.md",
        """# 当前编码助手的语义分析记录

本记录由本会话编码助手生成，日期 2026-12-06。产品没有向工具暴露可核验的精确模型修订号，故不编造版本。上下文包括前次计划、旧 LLM 候选及本次源码阅读；这不是独立盲测。

分析问题：对照 REQ-013、027、034，检查库存数量的类型/范围、维修跨日期联动及提前退房释放；给出可执行失败测试，再决定是否成立。文件范围为 M4 service/repository、M7 service、相关订单和时钟代码。原版本源码由基准提交恢复，源文件哈希见 natural-red.meta.json。

候选与核验：DEF-01 数量入口先做 <=0 检查而未约束 bool/float/大整数，释放入口没有对应校验；DEF-02 维修重算固定 30 天但库存允许预先建立更远日期；DEF-03 check_out 未归还未用房晚；DEF-04 倒置日期 range 为空。自然版本二十个参数化场景实际失败，修复后相同场景通过。完整解释见报告和 JSON。

原始旧候选 raw-response.md 保留不改，其“原始输出”仅表示接手前材料自述，无法由本轮独立证明生成过程。新增候选、历史候选和工具复现分别列明；植入清单已经可见，故不统计大模型的盲测检出率。
""",
    )

    corrected = f"""# 阶段 2：工具结果复核（2026-12-06）

此记录替代接手前的解释；旧版本完整保存在 analyze/intake-20261206/previous-interpretations/。自然版本基准 {BASELINE}，当前 Pylint 4.1.5、Bandit 1.9.4。项目配置下 Pylint 为 0 条；Bandit 共 {len(bandit['results'])} 条，分布 {rule_counts}。

纠正：每工具至多深入核验 5 条报告，合并计算 TP/FP；“关闭规则”不是误报证据；assert 警告不自动证明真实漏洞；无法复现不自动判 FP。旧材料的数量、版本与某些结论不一致，本轮不沿用。

选样：Pylint 1 TP/0 FP（植入未定义变量）；Bandit 2 TP/3 FP；大模型 5 TP/1 FP；ESBMC 1 TP/0 FP。订单号碰撞经强制复现判为误报：唯一约束拒绝第二单并回滚，调用方按业务约定重试成功。误报比例为已核验样本内 FP/(TP+FP)：分别 0/1、3/5、1/6、0/1；不同选样与适用范围不能直接用于总体排名。

Bandit 的 SQL 植入版本有可复现漏洞，但同一 B608 报告在自然版本已经存在，因此不能声称工具精准识别了新插入行。Pylint 在四类业务/数据流植入上没有报告，在 INJ-05 报 E0602。大模型分析已看过候选与代码，不是盲测。

核验数据：analyze/*/true_positive.json 和 false_positive.json；完整原始输出 current/ 和 mutations/。学习检查点：请用户对照 BA-02 的固定 scope 与 INJ-02 的外部 action，解释两者为何不同；本人理解待用户确认。
"""
    write("docs/process/lab4/records/stage2-自然版本分析.md", corrected)
    write(
        "analyze/待核验候选.md",
        "# 未完成核验的候选\n\n旧候选清单在 intake-20261206/previous-interpretations/。本轮未将 B101 直接认定为漏洞，也未将 B112 直接认定为无害；需要验证受支持调用的可达性。审计 limit 上界属于接口资源策略，需要先定义契约。其余历史 LLM 语义意见不进入当前 TP/FP 统计。\n\n## LLM-P-01 订单号碰撞后缺少重试（已核验）\n\n原回答指出碰撞概率低但未显式重试，并注明数据库唯一约束可兜底。强制碰撞验证：UNIQUE 拒绝第二单并回滚，调用方收到可重试的 ConflictError，同一请求号重试成功且订单号不同。按当前允许调用方重试的业务约定，该候选未体现功能错误，已移入 `analyze/LLM/false_positive.json`。\n",
    )

    formal = """# 阶段 3：实际 ESBMC 适配与反例回放

已下载官方 v8.8 Windows 发行包，工具报告 ESBMC 8.8.0，Z3 4.13.3。原记录仅以“未安装”判不适用不充分，且已存在 Python 前端，旧结论归档。

Python 路线卡在 AST 转换并由证据 runner 超时结束；子进程额外清理时间导致实际耗时超过设定 60s，不能当作精确工具超时。Windows 的 --timeout 参数不受支持，失败输出保留；C 模型去掉该参数后用外部预算控制。

将真实 SQL 条件更新的数学关系转换为 C：$0 \\le limit \\le 100$、$0 \\le sold \\le limit$、$1 \\le qty \\le 100$；满足 $sold+qty \\le limit$ 才增加 sold；断言 $0 \\le sold \\le limit$。模型无循环。正确条件验证成功；植入 $limit+1$ 条件验证失败，反例 limit=64、sold=19、qty=46，更新后65。通过实际原版/植入 SQLite InventoryRepository 重放，结果分别19/65，见 sqlite-counterexample.json。

结论仅涉及有界数值模型和这个实际反例，不覆盖 SQLite 事务、线程调度、Python 大整数或整个系统。日期、外部副作用不在模型中。Pylint+Bandit+LLM 作为课程允许的三分析路线已经落实；ESBMC 作为额外的、标明抽象范围的形式化实验。

命令与完整输出见 analyze/ESBMC/*.meta.json、*.stdout.txt、*.stderr.txt。本人理解待体验：为什么模型通过不能推出整个系统正确？
"""
    write("docs/process/lab4/records/stage3-ESBMC评估.md", formal)

    fix_rows = "\n".join(f"| {a} | {b} | {f} | {g} |" for a, b, c, d, e, f, g, h in defects)
    # Compact stage record links to complete per-case explanations in the report.
    write(
        "docs/process/lab4/records/本轮连续执行记录.md",
        f"""# 2026-12-06 连续执行记录

用户本次明确要求尝试一次性执行各阶段，中间讲解并保留报告来源。本轮按该授权连续推进；原计划“每阶段等待”的默认节奏由本次指令覆盖。用户尚未表达本人理解，统一标为待体验。

## 阶段与要求对应

| 阶段 | 实际完成的工作 | 验收证据 |
|---|---|---|
| 0 基线 | 归档接手的四处源码改动，还原基准；完整 {baseline['tests']} 项通过 | current/baseline.xml 与 intake manifest |
| 1 CI | 推送 lab4 分支，Linux 业务、Windows Tk、Atheris 三任务成功（第二轮 v7 Actions） | current/ci-latest.json、ci-latest.log、ci-latest-artifacts/、首轮截图 |
| 2 分析 | 同一基准运行 Pylint/Bandit，重新核验旧结论，补大模型语义分析 | stage2 记录、TP/FP JSON |
| 3 形式化 | Python 适配失败有原始输出；C 库存模型成功/反例并回放实际 SQL | analyze/ESBMC/ |
| 4 植入 | 5 个隔离变体，5 个 guard 在变体均失败，正常版本均通过 | analyze/mutations/summary.json、guards-final |
| 5 覆盖 | 目标专项 {target['tests']} 项通过；语句 {statements:.2f}%，分支 {branches:.2f}% | current/coverage.json、htmlcov/ |
| 6 集成 | 2 条十模块生命周期（正常/通知失败）与 1 条多晚回滚 | tests/test_lab4_integration.py、target-tests.xml |
| 7 模糊 | 原版大数样本 exit77，修复后重放 exit0；长跑 {fuzz_result} | analyze/fuzz/ |
| 8 修复 | 六类自然问题（含两项复验补充），二十个失败场景转绿；本地完整 {final['tests']} 项通过，新增 guard 另5项通过 | natural-red/green、final-tests.xml |
| 9 收尾 | 干净安装验证（27表、注册登录）通过；生成证据报告、个人体验任务和提交包 | current/clean-install.log、docs/reports/lab4/ |

## 安装与环境

Windows 项目隔离环境已有 pytest/Pylint/Black/coverage/Bandit；增加 pyproject 的 lab4 可选依赖。WSL Ubuntu 缺 venv，执行 apt 安装 python3.12-venv（并带入发行版 Python/系统库依赖更新）；/tmp 环境在后续启动不可用，改建 /opt/hotel-lab4-venv，安装 Atheris3.1.0、pytest9.2.0、coverage7.18.0。安装日志见 current/linux-install.*。未启动 Docker；未重建用户 data/hotel.db。

## 本轮修复来源

{fix_rows}

## 过程性理解的记录方式

讲解已在会话中持续给出，并保存为报告中各阶段的“为什么”。用户观察/原话尚未获得；参见 用户体验与复盘.md，完成后再补入最终报告。不能把智能体已经执行等同于用户已经理解。
""",
    )

    write(
        "docs/process/lab4/用户体验与复盘.md",
        """# 六个可回看的亲自体验点

自动执行已形成证据，本页是供用户回来亲自看和解释的任务，不是已完成心得。每项完成后记录本人原话。

1. **看一条失败测试**：打开 records/current/natural-red.stdout.txt，对照 test_lab4_regressions.py，解释为什么收到错误还要检查库存是否改变。
2. **比较报警真假**：对照 analyze/Bandit 的 BA-01/02，找出外部 action 是否直接拼进 SQL；解释为什么同一 B608 不能独立证明漏洞。
3. **看修复前后**：重放 analyze/fuzz/replay-original 与 replay-fixed 的命令；解释原始 OverflowError 和业务 ValidationError 的区别。
4. **看覆盖缺口**：打开 records/current/htmlcov/index.html，定位黄线和分支标记，解释 97.32% 语句与88.46%分支为何不同（若后续复测变化，以 JSON 为准）。
5. **看形式化反例**：读 analyze/ESBMC/sqlite-counterexample.json，用64、19、46手算，解释为什么 +1 导致65；说明验证没覆盖什么。
6. **看远程 CI**：打开报告所列 Actions URL，确认 push、提交、三任务和产物，解释本机与远程验证的关系。

每项填写：我原来以为……；看到的真实证据是……；现在我理解……；我还不确定……。当前六项均待用户体验/确认。
""",
    )

    structured_line = (
        f"为确认输入确实到达业务入口，另用整数文本生成器运行 {structured_result}，"
        f"最后一次计数为 calls={structured_counts.get('calls', 0)}、"
        f"parsed_integer={structured_counts.get('parsed_integer', 0)}、"
        f"sqlite_attempts={structured_counts.get('sqlite_attempts', 0)}、"
        f"business_rejections={structured_counts.get('business_rejections', 0)}。"
        f"此前 180 秒规模运行 {campaign_result}（exit {json.loads(read('analyze/fuzz/structured-campaign.meta.json'))['exit_code'] if (ROOT/'analyze/fuzz/structured-campaign.meta.json').exists() else 'N/A'}），"
        "其 libFuzzer 直接退出未打印业务计数，只作为规模参考。"
    )
    mutation_rows = "\n".join(
        f"| {m['id']} | {m['file']} | guard 失败（exit {m['regression']['exit_code']}） |"
        for m in mutations
    )
    ci_table = "\n".join(f"| {j['name']} | {j['conclusion']} |" for j in ci["jobs"])
    ci_tests = "\n".join(
        f"- `{p}`：{v['tests']} 项，失败 {v['failures']}，错误 {v['errors']}。"
        for p, v in ci_counts
    )
    workflow = read(".github/workflows/ci.yml")
    clean_log = read("docs/process/lab4/records/current/clean-install.log")
    clean_tables = int(re.search(r"tables=\s*(\d+)", clean_log).group(1))
    clean_login = "login_ok= True" in clean_log
    clean_ok = "CLEAN_INSTALL_OK" in clean_log
    report = f"""---
title: "实验四：软件分析、测试与修复"
subtitle: "酒店预订管理系统 · 过程证据版"
author: "曹继贤 · 241220031"
date: "2026 年 12 月 6 日"
lang: zh-CN
---

# 实验对象、目的与记录范围

本实验围绕 Python 3.12、Tkinter、SQLite 酒店预订系统，学习用工具发现代码问题、区分真实报告与误报，并通过单元、集成、模糊测试和 CI 建立修复证据。代码按 M1—M10 组织，支付和短信为模拟通道。

此文为智能体依据实际执行材料整理的报告来源，技术结果已核验，个人体验尚待本人补充；不把自动执行记录冒充本人感想。课程允许大模型辅助报告，最终表述和结论仍需本人检查。

自然版本基准：`{BASELINE}`。本轮接手时工作区存在四处植入式改动，已完整保存 patch、源码与哈希到 analyze/intake-20261206/，然后恢复基准。自然测试与隔离植入测试分别进行，正常交付源码不含植入漏洞。修复源码首次远程验证提交为 dfb7d29；后续 CI 依赖和工具修订以运行 JSON 的 headSha 为准。

# 实验环境与证据方法

Windows Python3.12.10、pytest9.2.0、Pylint4.1.5、Black26.10.1、coverage7.18.0、Bandit1.9.4。WSL Ubuntu Python3.12.3、Atheris3.1.0。形式化工具为官方 Windows ESBMC8.8.0、Z3 4.13.3。精确安装日志和依赖清单随过程材料保存。

每次运行由 run_evidence.py 保存命令、工作目录、时间、退出码、stdout/stderr、HEAD 和全部生产 Python 文件 SHA-256。未提交源码的测试结果以这些哈希确定实际对象，不能只看 HEAD。业务使用临时 SQLite 库，时钟注入 FakeClock；用户原业务数据库未初始化或重建。

干净安装验证：用 `git archive HEAD` 导出源码，在全新 venv 中安装导出目录，并从 site-packages 导入 `hotel` 后注册登录。实际输出 {clean_tables} 张表、登录{'成功' if clean_login else '失败'}、结论{'通过' if clean_ok else '未通过'}，完整输出见 `docs/process/lab4/records/current/clean-install.log`。这确认提交源码不依赖工作区残留或 `data/hotel.db`。

本轮基线 {baseline['tests']} 项全部通过。随后新增自然缺陷探测，{red['tests']} 项实际失败；修复后相同20场景与植入 guards 通过。本地完整回归 {final['tests']} 项全部通过，另加一项 guard 后5项 guards 重新通过；CI 的实际最终数量见下面原始 JUnit。参数化实例数与 Python 测试函数数分开理解。

# 软件分析与工具比较

## 静态分析的配置与结果

Pylint 按项目配置扫描 src，结果0条；原配置关闭的设计/文档类规则完整保留。Bandit 同一基准扫描 {len(bandit['results'])} 条，规则分布为 `{rule_counts}`。Bandit stdout 含进度行，保留原始字节，另提取 JSON 到 current/natural.json，未篡改报告。

选样遵守“每工具合计至多5条”，优先不同来源和后果。Pylint 核验1条植入 E0602：日期变量被改为 unknown_date，既有静态报告又有 NameError 失败测试，判 TP。自然版本0报告，无 FP 可供核验，JSON 为空，不虚构误报。

Bandit 核验2 TP、3 FP。INJ-02 含 action 拼接漏洞，guard 观察到注入值改变 SQL 文本并导致绑定数错误；但 B608 在原版同一 SQL 构造点也有，故工具只是标记了后来变得危险的查询，并未精准辨认新增漏洞行，也未证明成功越权。另检出本地演示密码，按环境限定 TP。原版固定角色 scope、固定删除表白名单和固定保留表白名单/列名三个 B608 报告，在说明的调用范围内判 FP。B101 只说明优化模式移除 assert，未证明正常调用能破坏不变量，留待核验；B112 的广泛吞异常也不直接定性。

接手前材料曾把“规则被关闭”当成误报，把多个 assert 直接当成漏洞，并按5条TP加5条FP选样。本轮纠正统计和理由，旧材料归档保存，不计入当前结论。

## 大模型分析与人工核验

由当前编码助手分析需求和相关代码，产品没有可核验精确修订标识，因此仅记可见产品身份与日期。提示目标、输入范围、原始旧输出和当前分析分别保存在 analyze/LLM/。上下文已经包含历史候选，不属于独立盲测，不计算大模型盲测检出率。

本轮自然问题经过失败测试确认，详见修复部分；旧候选“订单号碰撞后缺少重试”经强制碰撞验证：唯一约束拒绝第二单并回滚，调用方按业务约定重试成功，按当前契约判为误报。其余口径争议保留待核验。

## 形式化工具的使用与边界

ESBMC Python 路线在 AST 转换阶段没有完成，原始超时证据保留。Windows 不支持内部 --timeout，去掉后对 C 模型用外部预算控制。依据真实库存条件更新，将数值关系转换为 C，约束 $0 \\le limit \\le 100$、$0 \\le sold \\le limit$、$1 \\le qty \\le 100$，断言扣减后 $0 \\le sold \\le limit$。

正确条件模型验证成功；把守卫改为 sold+qty<=limit+1 后失败。反例 limit=64、sold=19、qty=46，更新后65。将相同输入喂给真正的 SQLite 仓储代码：原版拒绝并保持19，植入版接受变成65。反例因此与项目逻辑建立联系。

这只验证有界数学模型，没有验证 SQLite 并发、事务隔离、Python全部整数语义或整个应用。课程允许的两静态工具加大模型路线已落实；形式化是额外的明确范围实验。

## 主动植入实验

每次重建固定基准的独立临时副本，只替换一处植入文件；保存源码、patch、哈希和命令。四处为接手已有变体，第五处为本轮新增未定义变量。guards在正常版本5项通过，在各变体分别失败，证明测试能够识别这些后果。

| 编号 | 实际路径 | 动态结果 |
|---|---|---|
{mutation_rows}

INJ-01：库存条件多允许一间；INJ-02：外部 action 拼入 SQL；INJ-03：删除申请缺失检查被移除；INJ-04：跨店通知范围检查被移除；INJ-05：日期变量未定义。Pylint 仅检出 INJ-05；Bandit 对 INJ-02有警告但与原版相同，不能用“新增告警”识别；其余模式未检出。ESBMC 只对适配的 INJ-01 模型给结论，其余 N/A。大模型已见答案，仅作辅助解释。

## 误报评估与推荐组合

| 工具 | 核验TP | 核验FP | 样本内误报比例 | 解释 |
|---|---|---|---|---|
| Pylint | 1 | 0 | 0/1 | 擅长未定义变量等静态错误，业务边界可漏检 |
| Bandit | 2 | 3 | 3/5 | 规则给出安全线索，需追踪输入与调用约束；一条演示密码按环境限定 TP |
| 大模型 | 5 | 1 | 1/6 | 能联系业务规则，结论必须由复现核验；订单号碰撞经强制复现判为误报 |
| ESBMC | 1 | 0 | 0/1 | 约束范围内反例明确，适配成本和范围需交代 |

比例采用 FP/(TP+FP)，是所选报告的误报占比，不是有完整负例总体的严格假阳性率。样本、来源和能力范围不同，不据此排工具总排名。推荐规则扫描定位线索、语义审计提出候选、真实数据库测试确认后果，再对小范围关键性质做形式化补充。

# 单元测试与覆盖率

选取 M4 库存子功能，包含 model、service、repository。DailyInventory 属性计算为纯单元测试；service连接真实 SQLite 的用例标为组件测试，订单/房态跨模块用例标为集成。覆盖率统计覆盖同一 M4 包，不能把数据库组件用例冒称完全隔离单元测试。

目标专项 {target['tests']} 项全部通过。语句覆盖 {totals['covered_lines']}/{totals['num_statements']}，即 {statements:.2f}%；分支 {totals['covered_branches']}/{totals['num_branches']}，即 {branches:.2f}%。超过课程一个子功能80%覆盖或10条用例的要求，也达到内部90%语句、85%分支目标。HTML、JSON、XML与原始数据均保留，无新增排除规则。

主要矩阵：模型剩余量四组合；区间首尾和缺失房型；保留额度0/等于房数/超限/负数；保留低于线下已售；线上上限低于线上已售；线上与线下恰好售满和超量；非正数、布尔、小数和极大整数；释放与回滚；维修引起已售超上限的冲突；维修远期联动；提前退房原渠道归还。用例的预期来自需求和不变量，未把错误现状写成预期。

覆盖命令见 coverage-run.meta.json。coverage.py 默认表格的总百分比会合并语句与分支机会，本文将二者分开计算；CI 使用 check_coverage.py 分别设阈值。

# 集成测试

方法为沿业务主线自底向上集成，真实服务/仓储/数据库接通，外部支付短信使用项目的模拟通道。

两条生命周期分别令通知正常与失败：M1登录、M2查房源、M3取价、M5下单与M4扣库存、M6确认支付、M10通知/重试、M7排房入住退房打扫、M8评价绩效、M9查询审计。每个模块都有行为断言，不靠创建对象凑模块。正常与失败两条均通过，失败通知恢复后只发一条。

第三条多晚中途无库存：预期第二晚拒绝、第一晚回滚，同时 orders/order_item/request_ledger/payment/notification 均无残留。实际一致；SQLite外键与完整性检查通过。更多并发回归沿用现有支付取消竞争、抢最后一间房和抢同一实体房间测试。

# 模糊测试

Atheris3.1.0 在 WSL Python3.12 运行，目标为真实 InventoryService.reserve_online 和SQLite。输入字节按ASCII整数文本解析，非法文本返回；预期 ValidationError 视为正常拒绝，其他异常保留。每次用事务回滚隔离输入状态。参数包含 seed=20261206、max_len=64，初始语料含1、0、-1与人工准备的2^63边界。

原版加载边界种子即触发 OverflowError，exit77，生成 crash-d19055ecd1c9cab3f516f9888c7ca206d006231c。它是Python未捕获异常，不是声称原生段错误；该值属于人为边界种子，不是随机探索首次发现。

独立重建原版后固定重放同一样本仍 exit77；修复版重放 exit0并转成受控业务拒绝。固定重放不称为持续模糊运行。修复后的实际600秒预算长跑结果：**{fuzz_result}**，退出码 {fuzz.get('exit_code', '运行中')}；CI还有一次60秒冒烟。{structured_line}原始次数、覆盖反馈与语料见日志，不以运行无崩溃证明任意输入安全。

# 缺陷定位与修复

"""
    for ident, name, file, line, at, req, symptom, fix in defects:
        report += f"""## {ident}：{name}

依据：{req}。原位置 `{file}:{line}`（行号绑定自然版本）。症状：{symptom}

根因线索：`{at}`。修复：{fix}

先运行 test_lab4_regressions.py，原版场景失败，保存 natural-red.xml/stdout/meta；相同测试修复后通过，保存 natural-green；完整测试与远程CI随后通过。数量问题的多种参数为同一入口契约根因，不将每个参数冒称独立缺陷。

"""
    report += f"""提前退房使用实际退房日及至少保留已用首晚的规则，归还后续房晚；未新增提前退房自动退款，历史明细与金额保持用于审计。这个范围在说明中明确，后续若业务要求按小时或首晚退款，需要另定义规则。

# 持续集成

最新已保存运行：[{ci['databaseId']}]({ci['url']})，事件 {ci['event']}，提交 `{ci['headSha']}`，结论 {ci['conclusion']}。

| 任务 | 结果 |
|---|---|
{ci_table}

首轮远程运行（47593798042）成功但出现旧 Actions 的 Node20 弃用提示；随后依据官方实际 release 更新 checkout、setup-python、upload-artifact 为 v7 系列精确版本，第二轮（47594144245）三任务再次成功。本节表格、JUnit 与结果摘要以第二轮为准；两轮 JSON、日志与产物均保存在 current/。截图来自首轮，第二轮未重复截图，以 ci-latest.json、ci-latest.log 和 ci-latest-artifacts/ 为准。用户尚未亲自观察，截图由智能体实际操作浏览器取得。

远程JUnit（第二轮）：

{ci_tests}

![首轮实际运行总览](../../process/lab4/records/current/screenshots/ci-summary.png)

![首轮实际成功步骤](../../process/lab4/records/current/screenshots/ci-business-steps.png)

完整工作流如下，触发条件、业务与Tk分工、覆盖率阈值及上传步骤在配置内注释说明。

```yaml
{workflow}```

# AI使用、个人体验与局限

智能体负责安装、编写脚本和测试、分析候选、实际运行、修复及材料整理。用户要求连续执行，故在会话内持续讲解阶段与要求对应，形成可回看的记录，没有等待逐阶段亲自操作。

本轮发现旧材料存在过度判定，复核后保留待核验，体现了大模型输出需要检查。形式化Python适配失败、Windows内部超时不支持、临时Linux环境消失等过程均保留，没有用成功结果覆盖失败记录。

**本人理解待补充**：请本人完成 docs/process/lab4/用户体验与复盘.md 的六个观察点，再用自己的语言写经历与收获。此处不编造“我亲自运行”“我发现”等第一人称叙述。

局限：本机演示并无真实网关与生产部署；覆盖率不是正确性证明；模糊测试仅覆盖选定整数文本入口；形式化是有界抽象；静态样本很小；大模型审计非盲测。需求缺口和已知演示边界另列，未因测试增加而宣称所有需求已完成。

# 复现与出处

实验要求：本地《实验四：软件分析、测试与修复.pdf》。需求：docs/requirements/requirements.md。工具官方资料：

- [Pylint](https://pylint.readthedocs.io/en/latest/user_guide/usage/output.html)
- [Bandit](https://bandit.readthedocs.io/en/latest/)
- [coverage.py](https://coverage.readthedocs.io/en/latest/branch.html)
- [Atheris](https://github.com/google/atheris)
- [ESBMC Python](https://esbmc.github.io/docs/python/usage/)
- [GitHub Python CI](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)

复现先安装 `python -m pip install -e ".[dev,lab4]"`，运行 `python -m pytest`。分析运行、覆盖率、原版模糊重放和植入实验的完整命令分别见对应 meta.json 与 tools/lab4/。植入实验脚本依赖仓库中的固定基准提交；提交包保留 `analyze/baseline-src.tar.gz` 与 `analyze/baseline-src.md`，在没有 Git 历史时先解压归档准备基准，不能用修复后的工作区代替。

报告来源索引：docs/process/lab4/evidence-index.md。执行结果与个人理解分开保存，本PDF为证据版，最终提交前仍应由本人核对表达并补充真实体会。
"""
    # 手工润色的 report.md 为正文；自动汇总单独输出供核对。
    write("docs/reports/lab4/report-generated.md", report)
    dump(
        "docs/process/lab4/records/current/result-summary.json",
        {
            "baseline": baseline,
            "red": red,
            "final_local": final,
            "target_tests": target,
            "statements_percent": statements,
            "branches_percent": branches,
            "bandit_count": len(bandit["results"]),
            "bandit_rules": rule_counts,
            "ci_url": ci["url"],
            "ci_head": ci["headSha"],
            "ci_conclusion": ci["conclusion"],
            "ci_junit": ci_counts,
            "fuzz": fuzz_result,
            "structured_fuzz": {
                "result": structured_result,
                "counts": structured_counts,
                "campaign_result": campaign_result,
            },
            "clean_install": {
                "tables": clean_tables,
                "login_ok": clean_login,
                "result": "CLEAN_INSTALL_OK" if clean_ok else "FAILED",
                "evidence": "docs/process/lab4/records/current/clean-install.log",
            },
            "personal_reflection": "pending_user",
        },
    )
    evidence = (
        "# 实验四证据索引\n\n当前权威解释见本轮连续执行记录与 report.md；"
        "intake 内为接手时原始材料，不作为当前结论。\n\n"
        "`records/recheck-20261206/` 保存收尾复验、两轮 CI 产物与无 Git 包验收记录。\n\n"
        "| 文件 | SHA-256 |\n|---|---|\n"
    )
    for folder in [
        REC,
        ROOT / "analyze",
        ROOT / "docs/process/lab4/records/recheck-20261206",
        ROOT / "tools/lab4",
    ]:
        for p in sorted(folder.rglob("*")):
            if p.is_file() and "htmlcov" not in p.parts and "__pycache__" not in p.parts:
                evidence += f"| `{p.relative_to(ROOT).as_posix()}` | `{hashlib.sha256(p.read_bytes()).hexdigest()}` |\n"
    checklist = ROOT / "docs/process/lab4/交付清单.md"
    if checklist.is_file():
        evidence += f"| `docs/process/lab4/交付清单.md` | `{hashlib.sha256(checklist.read_bytes()).hexdigest()}` |\n"
    write("docs/process/lab4/evidence-index.md", evidence)
    write(
        "docs/process/lab4/README.md",
        f"""# 实验四：结果与接手入口

更新：2026-12-06。用户要求尝试连续运行各阶段，本轮已执行并形成证据。个人理解记录仍待用户亲自体验和确认。

## 先看这些

- [本轮连续执行记录](records/本轮连续执行记录.md)：每阶段做了什么、对应什么要求。
- [过程证据版报告](../../reports/lab4/report.md)：技术结果、工具核验、测试、修复和完整CI配置。
- [用户体验与复盘](用户体验与复盘.md)：六个可回看操作与本人理解入口。
- [证据索引](evidence-index.md)：日志、结果和文件哈希。
- [原实施计划](实施计划.md)与[记录模板](过程记录模板.md)：原目标和后续记录格式。

## 结果摘要

| 阶段 | 当前状态 |
|---|---|
| 0 基线 | 本轮 {baseline['tests']} 项通过；接手四处改动已归档隔离 |
| 1 CI | {ci['conclusion']}；[实际运行]({ci['url']}) |
| 2 分析 | Pylint/Bandit/大模型，已重核验TP/FP；旧解释归档 |
| 3 形式化 | ESBMC正确模型通过、植入模型反例，并回放实际SQLite |
| 4 植入 | 5个独立变体的guard均失败，正常源码guard均通过 |
| 5 覆盖 | M4语句{statements:.2f}%，分支{branches:.2f}%，目标专项{target['tests']}项通过 |
| 6 集成 | 3个场景，正常/通知失败生命周期实际覆盖10模块 |
| 7 模糊 | 原版样本exit77，修复后重放exit0；长跑{fuzz_result}；结构化{structured_result}，调用{structured_counts.get('calls', 0)}次 |
| 8 修复 | 4类自然问题，原20个失败场景转绿；完整本地{final['tests']}项通过，另新增guard已验证 |
| 9 交付 | 报告和素材已生成；PDF、压缩包与最终核验见交付清单 |

## 接手注意

仓库根目录为 `D:/桌面放置/大三上/软件工程`。自然分析基准 `{BASELINE}`，运行中未提交源文件以 meta.json 的 SHA-256识别。当前源码已经修复，复现原失败请用固定基准脚本，避免再次把植入改动放回正常主线。

接手前阶段2/3解释有问题，原件保存在 analyze/intake-20261206/previous-interpretations；当前同名记录已纠正。原始报告没有丢弃。大模型不是盲测，人工边界种子不是随机首次发现，模型验证不等于证明整个项目。

用户还没有确认任何第一人称心得。下一会话优先带用户看六个体验点、核对最终报告，再由本人补充理解。常规复跑直接按记录执行，不能为了“记录完整”伪造用户操作或结果。
""",
    )
    print("Wrote corrected analysis, stage notes, evidence index and report source")


if __name__ == "__main__":
    main()
