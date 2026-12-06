# 阶段 2：自然版本工具分析

- 日期：2026-12-06
- 检测版本：`7f15722c7163fc6c275d9675a599d22b6674dbc6`（lab4 分支，源码与 main 一致）
- 目标：在未人为注入缺陷的版本上跑通 Pylint、Bandit、LLM 三条路线，形成可核对的 TP/FP，并记录选样规则与漏检情况。

## 1. 运行记录

| RUN | 工具 | 命令 | 结果 | 原始证据 |
|---|---|---|---|---|
| RUN-0005 | Pylint 3.3.8（项目配置） | `pylint src/hotel` | 10.00/10，0 条 | `analyze/Pylint/raw/pylint.json` |
| RUN-0006 | Pylint 3.3.8（全规则探索） | `pylint src/hotel --enable=all` | 442 条，主要是 C0116/C0115/R0901 | `analyze/Pylint/raw/pylint-all.json` |
| RUN-0007 | Bandit 1.9.4 | `bandit -r src/hotel -f json` | 19 条：B101×12、B608×3、B112×1、B105×1 | `analyze/Bandit/raw/bandit.json` |
| RUN-0008 | LLM（当前编码助手） | 按 `analyze/LLM/prompt.md` 审计自然版本 | 10 条候选 | `analyze/LLM/raw-response.md` |

Pylint 全规则运行的 442 条构成为：C0116×288、C0115×87、R0901×21、I0011×11、I0020×11、R0801×10、R0401×8、C1805×4、R0903×2。项目配置有意关闭 docstring、重复代码、循环导入等类别，因此“项目配置 0 条”与“全规则 442 条”并不矛盾。

## 2. 选样规则

1. 每个工具最多核验 5 条 TP、5 条 FP，优先覆盖不同规则与不同文件；
2. 安全类报告优先核对“污点是否真的可达”，而不是只看规则命中；
3. 风格类报告只有在该建议不改变语义时才可能判 TP；若项目配置已明确关闭，判 FP；
4. LLM 报告必须给出可触发的调用路径；仅靠“可能”的猜测判 FP 或待验证；
5. 原始报告字段（文件、行号、规则、严重度）保持不变，判定与理由另存 JSON。

## 3. Pylint 判定

### 真阳性（4）

| ID | 位置 | 规则 | 结论 |
|---|---|---|---|
| PYLINT-TP-01 | `src/hotel/ui/manager_extra.py:96` | C1805 | `index == 0` 可简化，`notebook.index()` 返回 int，建议成立 |
| PYLINT-TP-02 | `src/hotel/ui/manager_extra.py:113` | C1805 | 同上，approve 分支 |
| PYLINT-TP-03 | `src/hotel/ui/manager_extra.py:126` | C1805 | 同上，reject 分支 |
| PYLINT-TP-04 | `src/hotel/ui/theme.py:169` | C1805 | `index` 来自 enumerate，简化成立 |

这 4 条都是可读性/惯用法问题，不改变行为；没有把它包装成安全缺陷。

### 假阳性（5）

| ID | 位置 | 规则 | 判定理由 |
|---|---|---|---|
| PYLINT-FP-01 | `src/hotel/context.py:30` | C0115 | 项目配置关闭 docstring 检查；内部装配类 |
| PYLINT-FP-02 | `src/hotel/context.py:46` | C0116 | 同上 |
| PYLINT-FP-03 | `src/hotel/seed.py:17` | C0116 | 同上，函数名已表达用途 |
| PYLINT-FP-04 | `src/hotel/ui/app.py:291` | R0901 | 继承深度来自 Tkinter/项目 Screen 基类，无法通过业务重构降低 |
| PYLINT-FP-05 | `src/hotel/m10_notify/model.py:35` | R0903 | 单方法 Protocol 是接口隔离设计，不是缺陷 |

未列入 JSON 的 R0401（UI 循环导入）与 R0801（重复代码）确实是结构问题，但属于重构建议；本轮按“每工具 5 条”上限留在候选清单，不作为 TP 计入修复。

## 4. Bandit 判定

### 真阳性（5，均为 B101）

| ID | 位置 | 规则 | 结论 |
|---|---|---|---|
| BANDIT-TP-01 | `src/hotel/core/db.py:89` | B101 | `assert self.conn is not None` 在 `-O` 下消失，事务连接保护失效 |
| BANDIT-TP-02 | `src/hotel/m04_inventory/service.py:42` | B101 | 插入后读回断言，`-O` 下可能返回 None |
| BANDIT-TP-03 | `src/hotel/m06_payment/service.py:103` | B101 | 支付流程依赖断言保证订单存在 |
| BANDIT-TP-04 | `src/hotel/m08_performance/service.py:68` | B101 | 审核评价时断言订单存在 |
| BANDIT-TP-05 | `src/hotel/m09_audit/service.py:111` | B101 | 删除审批后断言申请可读回 |

其余 7 条 B101 与上述同类，未重复占用名额。B101 是低危但真实：生产若用 `python -O` 启动，断言被移除，None 会在更远的位置爆炸。

### 假阳性（5）

| ID | 位置 | 规则 | 判定理由 |
|---|---|---|---|
| BANDIT-FP-01 | `src/hotel/m09_audit/repository.py:32` | B608 | `scope_sql` 来自 `_scope_of` 的角色常量，外部值均绑定 |
| BANDIT-FP-02 | `src/hotel/m09_audit/repository.py:107` | B608 | 表名/条件来自常量 `ORDER_DELETE_STEPS`，order_id 绑定 |
| BANDIT-FP-03 | `src/hotel/m09_audit/repository.py:112` | B608 | table/column 是内部字面量，cutoff 绑定 |
| BANDIT-FP-04 | `src/hotel/seed.py:14` | B105 | 演示种子账号密码，README 明示，不是生产凭证 |
| BANDIT-FP-05 | `src/hotel/core/events.py:60` | B112 | 事件总线有意隔离订阅者异常，通知层自己记录 FAILED |

关键反证：B608 的三处 f-string 拼接的都不是用户输入；`action` 与 `limit` 才是外部值，且都走占位符。B112 的异常并非静默丢失，`NotificationService._on_event` 会写入失败原因。

## 5. LLM 判定

### 真阳性（4）

| ID | 位置 | 结论 | 可达性 |
|---|---|---|---|
| LLM-TP-01 | `m04_inventory/service.py:108` | `release_online` 未校验 qty>0，负数会让已售数量增加 | 当前内部调用方传正数，边界不一致 |
| LLM-TP-02 | `m04_inventory/service.py:122` | `release_offline` 同样缺校验 | 同上 |
| LLM-TP-03 | `m09_audit/service.py:36` | `query_audit` 的 limit 无上下界；SQLite `LIMIT -1` 返回全部 | UI 默认 100，直接调用可绕过 |
| LLM-TP-04 | `m04_inventory/service.py:49` | `list_between` 未校验 end>=start，非法区间静默返回空 | 公共 service 方法 |

### 假阳性（5）

| ID | 位置 | 判定理由 |
|---|---|---|
| LLM-FP-01 | `m04_inventory/repository.py:59` | `MAX(...,0)` 是幂等补偿路径的防御，重复释放不应把已售变负 |
| LLM-FP-02 | `m10_notify/service.py:88` | 返回值语义问题，失败条目仍可查询，不是功能缺陷 |
| LLM-FP-03 | `m08_performance/service.py:118` | 订单量按下单日、入住率按房晚，是两个经营指标，不是同一口径 |
| LLM-FP-04 | `m09_audit/service.py:143` | 自然年切分是保留策略选择，且只统计不删除 |
| LLM-FP-05 | `m05_order/service.py:765` | 订单号有数据库唯一约束兜底，碰撞会回滚 |

LLM-08（通知异常被吞）经人工核验为 FP：符合 REQ-029，且失败原因已落库。

## 6. 漏检与后续利用

- Pylint/Bandit 都没有发现 LLM-TP-01~04 这类“缺少边界校验”的功能缺陷；这说明静态规则工具与语义审计互补。
- Bandit 的 B101 属于 `-O` 运行假设，普通 pytest 不会触发；后续修复把它们改成显式异常。
- LLM-TP-01~04 将进入阶段 8 的修复清单，并在阶段 5/6 补上失败先行测试。
- 阶段 4 会注入 4 个真实路径缺陷（SQL 注入、库存越界、资源泄漏、None 解引用），用于检验各工具能否发现“人为缺陷”，与本阶段的自然缺陷分开统计。

## 7. 产物

- `analyze/Pylint/true_positive.json`、`false_positive.json`
- `analyze/Bandit/true_positive.json`、`false_positive.json`
- `analyze/LLM/prompt.md`、`raw-response.md`、`true_positive.json`、`false_positive.json`
- `analyze/待核验候选.md`
- 原始输出：`analyze/Pylint/raw/`、`analyze/Bandit/raw/`

## 8. 结论

自然版本的工具结果以误报和低危问题为主：Pylint 项目配置下 0 条，Bandit 19 条中可辩护的 TP 是 5 类 B101，LLM 找到 4 个真实的边界校验缺口。下一阶段尝试 ESBMC；若 Python 前端不可用，则按计划回退为 Pylint+Bandit+LLM 三工具组合，并记录原因。
