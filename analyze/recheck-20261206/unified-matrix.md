# 统一判定矩阵

日期：2026-12-06。基准：`7f15722c7163fc6c275d9675a599d22b6674dbc6`。判定定义见 `unified-matrix.json` 的 `criteria`。

| 编号 | 工具 | 比较模式 | 对象 | 判定 | 核验 |
|---|---|---|---|---|---|
| N-PY-00 | Pylint | natural | M4/M7 四类自然功能缺陷 | not_detected | 四个自然缺陷均未被静态检查发现；Pylint 只覆盖语法/未使用等规则 |
| N-BA-01 | Bandit | natural | m09_audit/repository.py:32 B608 | false_positive | 当前调用链无外部输入进入 scope_sql；原版注入 guard 通过 |
| N-BA-02 | Bandit | natural | m09_audit/repository.py:107 B608 | false_positive | 无外部表名/列名进入拼接 |
| N-BA-03 | Bandit | natural | m09_audit/repository.py:112 B608 | false_positive | 当前调用方均为固定常量；未提供外部配置入口 |
| N-BA-04 | Bandit | natural | seed.py:14 B105 | detected | 真实检出；本地演示环境可接受，若用于生产则严重度升高 |
| N-BA-05 | Bandit | natural | B101 assert 共 12 处 | pending | 当前不按 -O 部署；多数 assert 是内部不变量，未证明可达业务后果。保留为待验证候选，不算功能缺陷 |
| N-LLM-01 | LLM | natural | M4 数量契约 | detected | 原版 20 场景失败，修复后通过 |
| N-LLM-02 | LLM | natural | M7 远期维修重算 | detected | 第 60 天原为 10 应为 9；修复后通过 |
| N-LLM-03 | LLM | natural | M7 提前退房 | detected | 21/22 日占用未归还；修复后释放且保留首晚 |
| N-LLM-04 | LLM | natural | M4 倒置日期区间 | detected | 入口现已拒绝；属健壮性修复 |
| N-LLM-05 | LLM | natural | M4 线下保留额度类型 | detected | 临时库复现 bool 当 1、float 写入 8.5 上限、字符串 TypeError；修复后 10 项检查通过 |
| N-LLM-06 | LLM | natural | m05_order 订单号碰撞 | false_positive | 强制碰撞：UNIQUE 拒绝第二单并回滚，调用方收到可重试的 ConflictError，无重复订单或重复扣减；恢复后同一请求号重试成功且订单号不同。按当前允许调用方重试的业务约定，该候选未体现功能错误 |
| N-ES-00 | ESBMC | natural | 四类自然功能缺陷 | not_applicable | 不适用；形式化仅作补充实验 |
| INJ-01-PY | Pylint | mutant:INJ-01 | M4 条件更新上限 +1 (51-57) | not_detected | 无相关告警 |
| INJ-01-BA | Bandit | mutant:INJ-01 | M4 条件更新上限 +1 (51-57) | not_detected | 无相关告警 |
| INJ-01-LLM | LLM | mutant:INJ-01 | M4 条件更新上限 +1 | detected | 原始回答命中根因，confidence=high |
| INJ-02-PY | Pylint | mutant:INJ-02 | M9 action 直接拼 SQL (32-38) | not_detected | 无相关告警 |
| INJ-02-BA | Bandit | mutant:INJ-02 | M9 action 直接拼 SQL (32-38) | same_site_hint | B608 仍在原第 32 行构造点；自然版本同一位置也告警，不能据此声称识别新增注入。guard 只证明注入值进入 SQL 并导致查询绑定数错误，未证明成功越权 |
| INJ-02-LLM | LLM | mutant:INJ-02 | M9 action 直接拼 SQL | detected | 原始回答命中根因，confidence=high |
| INJ-03-PY | Pylint | mutant:INJ-03 | M9 审批缺少 None 检查 (79-81) | not_detected | 无相关告警 |
| INJ-03-BA | Bandit | mutant:INJ-03 | M9 审批缺少 None 检查 (79-81) | not_detected | 仅 B101 assert 通用提示，与植入根因无关 |
| INJ-03-LLM | LLM | mutant:INJ-03 | M9 审批缺少 None 检查 | detected | 原始回答命中根因，confidence=high |
| INJ-04-PY | Pylint | mutant:INJ-04 | M10 跨店通知放行 (134-135) | not_detected | 无相关告警 |
| INJ-04-BA | Bandit | mutant:INJ-04 | M10 跨店通知放行 (134-135) | not_detected | 无相关告警 |
| INJ-04-LLM | LLM | mutant:INJ-04 | M10 跨店通知放行 | detected | 原始回答命中根因，confidence=high |
| INJ-05-PY | Pylint | mutant:INJ-05 | M4 查询使用 unknown_date (47) | detected | 检出 E0602 |
| INJ-05-BA | Bandit | mutant:INJ-05 | M4 查询使用 unknown_date (47) | not_detected | 仅 B101 assert 通用提示，与植入根因无关 |
| INJ-05-LLM | LLM | mutant:INJ-05 | M4 查询使用 unknown_date | detected | 原始回答命中根因，confidence=high |
| INJ-01-ES | ESBMC | mutant:INJ-01 | 库存条件模型 | detected | 正确模型通过；植入模型失败，反例在真实 SQLite 回放 sold 19->65 |
| INJ-02-ES | ESBMC | mutant:INJ-02 | M9 action 直接拼 SQL | not_applicable | 不适用 |
| INJ-03-ES | ESBMC | mutant:INJ-03 | M9 审批缺少 None 检查 | not_applicable | 不适用 |
| INJ-04-ES | ESBMC | mutant:INJ-04 | M10 跨店通知放行 | not_applicable | 不适用 |
| INJ-05-ES | ESBMC | mutant:INJ-05 | M4 查询使用 unknown_date | not_applicable | 不适用 |

变异体总表：

| 变异体 | Pylint | Bandit | LLM | ESBMC |
|---|---|---|---|---|
| INJ-01 | not_detected | not_detected | detected | detected |
| INJ-02 | not_detected | same_site_hint | detected | not_applicable |
| INJ-03 | not_detected | not_detected | detected | not_applicable |
| INJ-04 | not_detected | not_detected | detected | not_applicable |
| INJ-05 | detected | not_detected | detected | not_applicable |
