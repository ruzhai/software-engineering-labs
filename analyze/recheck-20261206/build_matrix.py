import json
from pathlib import Path

out = Path("analyze/recheck-20261206")
rows = []


def add(**kw):
    rows.append(kw)


add(id="N-PY-00", tool="Pylint", version="4.1.5", mode="natural", object="M4/M7 四类自然功能缺陷",
    claim="对 src 全量扫描无告警", precondition="默认 pyproject 规则",
    verification="四个自然缺陷均未被静态检查发现；Pylint 只覆盖语法/未使用等规则",
    verdict="not_detected", evidence=["analyze/recheck-20261206/pylint-natural.json"])
add(id="N-BA-01", tool="Bandit", version="1.9.4", mode="natural", object="m09_audit/repository.py:32 B608",
    claim="字符串构造 SQL 可能注入", precondition="scope_sql 为 _scope_of 固定片段，action/limit 参数绑定",
    verification="当前调用链无外部输入进入 scope_sql；原版注入 guard 通过",
    verdict="false_positive", evidence=["analyze/recheck-20261206/bandit-natural.json", "tests/test_lab4_injection_guards.py"])
add(id="N-BA-02", tool="Bandit", version="1.9.4", mode="natural", object="m09_audit/repository.py:107 B608",
    claim="字符串构造 SQL 可能注入", precondition="表名为 ORDER_DELETE_STEPS 固定白名单，order_id 参数绑定",
    verification="无外部表名/列名进入拼接", verdict="false_positive",
    evidence=["analyze/recheck-20261206/bandit-natural.json", "src/hotel/m09_audit/repository.py"])
add(id="N-BA-03", tool="Bandit", version="1.9.4", mode="natural", object="m09_audit/repository.py:112 B608",
    claim="字符串构造 SQL 可能注入", precondition="table/column 由 retention_summary 的固定字面量传入",
    verification="当前调用方均为固定常量；未提供外部配置入口", verdict="false_positive",
    evidence=["analyze/recheck-20261206/bandit-natural.json", "src/hotel/m09_audit/service.py"])
add(id="N-BA-04", tool="Bandit", version="1.9.4", mode="natural", object="seed.py:14 B105",
    claim="硬编码密码 secret1", precondition="仅用于本地演示种子，README 公开演示账号",
    verification="真实检出；本地演示环境可接受，若用于生产则严重度升高",
    verdict="detected", severity="environment-dependent",
    evidence=["analyze/recheck-20261206/bandit-natural.json", "README.md"])
add(id="N-BA-05", tool="Bandit", version="1.9.4", mode="natural", object="B101 assert 共 12 处",
    claim="assert 在 -O 下被移除", precondition="生产以 python -O 运行且 assert 承担控制流",
    verification="当前不按 -O 部署；多数 assert 是内部不变量，未证明可达业务后果。保留为待验证候选，不算功能缺陷",
    verdict="pending", evidence=["analyze/recheck-20261206/bandit-natural.json", "analyze/待核验候选.md"])
add(id="N-LLM-01", tool="LLM", version="Qoder 子代理/旧会话分析", mode="natural", object="M4 数量契约",
    claim="负数释放反增已售，bool/float 与大整数可入库", precondition="四个数量入口缺少严格整数校验",
    verification="原版 20 场景失败，修复后通过", verdict="detected",
    evidence=["docs/process/lab4/records/current/natural-red.xml", "docs/process/lab4/records/current/natural-green.xml"])
add(id="N-LLM-02", tool="LLM", version="Qoder 子代理/旧会话分析", mode="natural", object="M7 远期维修重算",
    claim="维修只更新 30 天窗口，遗留远期库存旧上限", precondition="先建立第 60 天库存，再维修到第 65 天",
    verification="第 60 天原为 10 应为 9；修复后通过", verdict="detected",
    evidence=["docs/process/lab4/records/current/natural-red.xml", "docs/process/lab4/records/current/natural-green.xml"])
add(id="N-LLM-03", tool="LLM", version="Qoder 子代理/旧会话分析", mode="natural", object="M7 提前退房",
    claim="提前退房未释放未使用房晚", precondition="多晚订单中途退房",
    verification="21/22 日占用未归还；修复后释放且保留首晚", verdict="detected",
    evidence=["docs/process/lab4/records/current/natural-red.xml", "docs/process/lab4/records/current/natural-green.xml"])
add(id="N-LLM-04", tool="LLM", version="Qoder 子代理/旧会话分析", mode="natural", object="M4 倒置日期区间",
    claim="end<start 静默返回空", precondition="调用方传反日期",
    verification="入口现已拒绝；属健壮性修复", verdict="detected",
    evidence=["docs/process/lab4/records/current/natural-red.xml", "docs/process/lab4/records/current/natural-green.xml"])
add(id="N-LLM-05", tool="LLM", version="Qoder 子代理/旧会话分析", mode="natural", object="M4 线下保留额度类型",
    claim="set_offline_reserved 只检查 reserved<0，接受 bool/float/字符串", precondition="调用方传入非整数值",
    verification="临时库复现 bool 当 1、float 写入 8.5 上限、字符串 TypeError；修复后 10 项检查通过",
    verdict="detected",
    evidence=["docs/process/lab4/records/recheck-20261206/natural-red-recheck.stdout.txt",
              "docs/process/lab4/records/recheck-20261206/natural-green-recheck.stdout.txt",
              "tests/test_lab4_recheck.py"])
add(id="N-LLM-06", tool="LLM", version="旧会话候选", mode="natural", object="m05_order 订单号碰撞",
    claim="订单号由秒级时间戳加随机后缀组成；同一秒内大量下单时碰撞概率低但未显式重试（数据库唯一约束可兜底）", precondition="两次生成相同 order_no",
    verification="强制碰撞：UNIQUE 拒绝第二单并回滚，调用方收到可重试的 ConflictError，无重复订单或重复扣减；恢复后同一请求号重试成功且订单号不同。按当前允许调用方重试的业务约定，该候选未体现功能错误",
    verdict="false_positive", evidence=["src/hotel/core/schema.py", "src/hotel/m05_order/service.py",
                                        "tools/lab4/verify_order_no_collision.py",
                                        "docs/process/lab4/records/improvement-20261207/order-no-collision/result.json",
                                        "analyze/LLM/false_positive.json"])
add(id="N-ES-00", tool="ESBMC", version="8.8 + Z3 4.13.3", mode="natural", object="四类自然功能缺陷",
    claim="有界 C 模型验证库存条件", precondition="仅限数值模型，不覆盖 SQLite 事务/Python 语义",
    verification="不适用；形式化仅作补充实验", verdict="not_applicable",
    evidence=["analyze/ESBMC/c-good-supported.stdout.txt"])

mutants = {
    "INJ-01": ("M4 条件更新上限 +1", "51-57", "写 +1 允许超卖一间"),
    "INJ-02": ("M9 action 直接拼 SQL", "32-38", "外部 action 进入 SQL"),
    "INJ-03": ("M9 审批缺少 None 检查", "79-81", "不存在申请解引用"),
    "INJ-04": ("M10 跨店通知放行", "134-135", "前台/店长未校验订单门店"),
    "INJ-05": ("M4 查询使用 unknown_date", "47", "未定义变量"),
}
for cid, (obj, lines, claim) in mutants.items():
    base = f"analyze/recheck-20261206/mutations/{cid}"
    add(id=f"{cid}-PY", tool="Pylint", version="4.1.5", mode=f"mutant:{cid}", object=f"{obj} ({lines})",
        claim="静态检查结果", precondition="目标 guard 在基准通过",
        verification="检出 E0602" if cid == "INJ-05" else "无相关告警",
        verdict="detected" if cid == "INJ-05" else "not_detected",
        evidence=[f"{base}-pylint.stdout.txt", f"{base}.xml"] + (["analyze/mutations/INJ-05.xml"] if cid == "INJ-05" else []))
    if cid == "INJ-02":
        bverdict = "same_site_hint"
        bver = "B608 仍在原第 32 行构造点；自然版本同一位置也告警，不能据此声称识别新增注入。guard 只证明注入值进入 SQL 并导致查询绑定数错误，未证明成功越权"
    elif cid in ("INJ-03", "INJ-05"):
        bverdict = "not_detected"
        bver = "仅 B101 assert 通用提示，与植入根因无关"
    else:
        bverdict = "not_detected"
        bver = "无相关告警"
    add(id=f"{cid}-BA", tool="Bandit", version="1.9.4", mode=f"mutant:{cid}", object=f"{obj} ({lines})",
        claim="安全规则扫描结果", precondition="目标 guard 在基准通过", verification=bver,
        verdict=bverdict, evidence=[f"{base}-bandit.stdout.txt", f"{base}.xml"])
    add(id=f"{cid}-LLM", tool="LLM", version="Qoder 子代理（每案独立空上下文）", mode=f"mutant:{cid}", object=obj,
        claim=claim, precondition=f"仅提供 {cid} 完整文件，不告知缺陷位置",
        verification="原始回答命中根因，confidence=high",
        verdict="detected", evidence=[f"analyze/recheck-20261206/llm/{cid}.answer.json",
                                      "analyze/recheck-20261206/llm/manifest.json",
                                      "analyze/recheck-20261206/llm/mutant_true_positive.json"])

add(id="INJ-01-ES", tool="ESBMC", version="8.8 + Z3 4.13.3", mode="mutant:INJ-01", object="库存条件模型",
    claim="有界整数模型：sold+qty<=limit", precondition="0..100 数值模型，无 SQLite 事务",
    verification="正确模型通过；植入模型失败，反例在真实 SQLite 回放 sold 19->65",
    verdict="detected", evidence=["analyze/ESBMC/c-mutant-supported.stdout.txt", "analyze/ESBMC/sqlite-counterexample.json"])
for cid in ["INJ-02", "INJ-03", "INJ-04", "INJ-05"]:
    add(id=f"{cid}-ES", tool="ESBMC", version="8.8 + Z3 4.13.3", mode=f"mutant:{cid}", object=mutants[cid][0],
        claim="未建模", precondition="该缺陷涉及 Python 调用链/SQL/权限，不在有界 C 模型内",
        verification="不适用", verdict="not_applicable", evidence=["analyze/ESBMC/inventory_good.c"])

payload = {
    "date": "2026-12-06",
    "baseline_commit": "7f15722c7163fc6c275d9675a599d22b6674dbc6",
    "criteria": {
        "detected": "工具输出或分析直接指出植入根因，且 guard/复现验证",
        "not_detected": "无相关输出",
        "same_site_hint": "告警位置与自然版本相同，未新增定位，不计检出",
        "false_positive": "告警/主张与调用链或数据库约束矛盾",
        "not_applicable": "工具抽象范围不覆盖",
        "pending": "需要先定义契约或证明可达性",
    },
    "rows": rows,
}
(out / "unified-matrix.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

lines = []
for r in rows:
    lines.append(f"| {r['id']} | {r['tool']} | {r['mode']} | {r['object']} | {r['verdict']} | {r['verification']} |")
md = ("# 统一判定矩阵\n\n日期：2026-12-06。基准：`7f15722c7163fc6c275d9675a599d22b6674dbc6`。"
      "判定定义见 `unified-matrix.json` 的 `criteria`。\n\n"
      "| 编号 | 工具 | 比较模式 | 对象 | 判定 | 核验 |\n|---|---|---|---|---|---|\n"
      + "\n".join(lines) + "\n\n变异体总表：\n\n"
      "| 变异体 | Pylint | Bandit | LLM | ESBMC |\n|---|---|---|---|---|\n")
vmap = {r["id"]: r["verdict"] for r in rows}
for cid in mutants:
    md += f"| {cid} | {vmap[cid + '-PY']} | {vmap[cid + '-BA']} | {vmap[cid + '-LLM']} | {vmap.get(cid + '-ES', 'not_applicable')} |\n"
(out / "unified-matrix.md").write_text(md, encoding="utf-8")
print("rows", len(rows))
print(md[-600:])
