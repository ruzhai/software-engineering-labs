---
title: "实验四：软件分析、测试与修复"
subtitle: "酒店预订管理系统"
author: "曹继贤 · 241220031"
date: "2026 年 12 月 7 日"
lang: zh-CN
---

# 实验对象与准备

本次实验继续使用酒店预订管理系统，在已有功能上进行代码分析、测试和缺陷修复。项目采用 Python 3.12、Tkinter 和 SQLite，分为 M1—M10 十个模块，分别处理账号、房源、定价、库存、订单、支付、房态、评价与绩效、审计、通知。支付和短信通过模拟通道完成。

实验重点放在库存及其上下游：预订会扣减库存，取消和提前退房会释放库存，房间维修会改变可售数量。这些操作既涉及数值边界，也涉及日期、事务和权限，适合用多种方法交叉检查。

分析基准为提交 `7f15722`，当时已有 166 项测试通过。实验分别保存原版、单独植入缺陷的副本和修复后的版本。测试使用临时 SQLite 数据库，通过 `FakeClock` 控制日期；运行命令、输出、退出码和文件哈希随结果保存。

| 工具或环境 | 版本 | 本次用途 |
|:-------------------|:-----------|:----------------------|
| Windows Python / pytest | 3.12.10 / 9.2.0 | 程序与自动化测试 |
| Pylint / Bandit | 4.1.5 / 1.9.4 | 一般代码规则与安全检查 |
| coverage.py / Black | 7.18.0 / 26.10.1 | 覆盖率与格式检查 |
| WSL Ubuntu Python / Atheris | 3.12.3 / 3.1.0 | 覆盖引导的模糊测试 |
| ESBMC / Z3 | 8.8.0 / 4.13.3 | 库存数值模型检查 |

## 要求与报告对应

| 课程要求 | 位置 | 完成情况 | 主要证据 |
|:---------------------|:-------|:-----------------------------------|:-------------------------|
| 三种分析工具 | 2.1–2.3 | Pylint、Bandit、大模型；ESBMC 直接分析超时，按允许路线改用第二种静态工具 | `analyze/` 各工具目录 |
| 植入与 TP/FP | 2.4 | 5 个变体；自然 5 TP/1 FP，植入根因命中 5/5 | `unified-matrix.json`、`mutant_true_positive.json` |
| 单元测试与覆盖率 | 3.1 | 库存专项 52 项；语句 150/151，分支 27/28 | `records/current/coverage.json` |
| 集成测试 | 3.2 | 10 个模块、3 条完整流程 | `tests/test_lab4_integration.py` |
| 模糊测试 | 3.3 | 原版大整数退出 77，修复后拒绝；两个入口均能发现超卖变体 | `analyze/fuzz/`、`fuzz-mutation-r3/` |
| CI 与截图 | 4、附录 | 业务 204 项、界面 18 项、冒烟 60 秒；运行 `47774215017` | `ci.yml`、`improvement-20261207/ci-47774215017/` |
| 缺陷修复（≥3） | 5 | 6 类问题，204 项业务回归通过 | `natural-red.xml`、`natural-green.xml` |

# 软件分析

## 静态分析与人工核验

Pylint 使用项目 `pyproject.toml` 中的配置，检查未定义变量、调用和代码结构；Bandit 扫描生产代码中的常见安全风险。运行命令为：

```powershell
python -m pylint src --output-format=json
python -m bandit -r src -f json
```

Pylint 在原版上没有报告问题。Bandit 共报告 19 条：14 条 B101（使用断言）、3 条 B608（字符串构造 SQL）、1 条 B112（捕获异常后继续）和 1 条 B105（硬编码密码）。本次选择代表性报告，沿调用关系检查输入来源，再结合测试判断实际后果。

三条 B608 分别涉及角色范围、删除表名和计数表名。原版中的这些片段来自固定代码或白名单，外部 `action`、`limit` 和订单编号使用参数绑定，因此三条判为误报。种子脚本中的演示密码符合 B105 规则，记为真实检出；其使用场景是本地演示。B101、B112 继续作为候选，后续核验需要结合断言用途和异常处理路径。

在 SQL 植入实验中，将 `action` 改为直接拼接后，输入 `x' OR 1=1 --` 改变了 SQL 结构，查询报出参数绑定数量错误。自然版本与植入版本在同一位置均有 B608，因此这条警告提供了检查线索；具体后果由测试确认，本次复现结果为查询报错。

## 大模型分析

自然版本分析向模型提供需求和关键模块，重点检查库存变化、日期范围、权限与事务。提示词要求每条候选包含代码位置、触发条件、预期行为、实际行为及复现方法。核心任务如下：

```text
检查酒店预订系统中可复现的功能、可靠性和安全问题。
重点检查参数边界、SQL 输入、库存扣减与释放、事务和权限。
每条给出文件与行号、触发条件、预期及实际行为、验证方法；
证据不足的候选标为待验证。
```

模型提出候选后，继续阅读调用方，并补充失败测试。详细取样记录包括五类真实问题：库存数量校验、远期维修库存更新、提前退房释放、倒置日期区间和保留额度类型校验。维修工单联动问题也完成修复，结果列入后文修复部分。

订单号候选提出“随机订单号可能重复落库，碰撞后缺少显式重试”。强制碰撞测试显示：第二条插入被 `orders.order_no` 唯一约束拒绝，事务回滚，调用方收到 `ConflictError`（订单提交冲突，请重试）；恢复生成器后同一请求号重试成功，订单号不同，库存没有重复扣减。缺少自动重试字面为真，但失败已转换为可重试错误，48 位随机后缀的碰撞概率可忽略，因此判为误报。复现脚本与结果见 `tools/lab4/verify_order_no_collision.py` 与 `records/improvement-20261207/order-no-collision/`。

植入实验另做五次单文件审查。每次提供一个文件的完整源码，使用独立上下文，要求输出行号、问题、触发条件、后果和置信度。五份回答均指出相应植入根因，命中数为 5/5。其他候选保留在原始回答中，详细分类围绕已验证的植入根因展开。提示词、回答和输入哈希保存在 `analyze/recheck-20261206/llm/`；自然版本记录在 `analyze/LLM/`。

## 形式化尝试

ESBMC 直接处理项目 Python 代码时，在源码转换阶段超时。按照实验允许的替代方案，本次使用 Pylint、Bandit 和大模型完成三种分析，并保留库存数值模型作为补充实验。

将库存扣减的判断与更新抽取为 C 模型，约束为：

$$
0\leq limit\leq100,\qquad 0\leq sold\leq limit,\qquad 1\leq qty\leq100.
$$

```c
if (sold + qty <= limit) sold += qty;
assert(sold >= 0 && sold <= limit);
```

正确条件验证通过。将条件改为 `sold + qty <= limit + 1` 后，工具给出 `limit=64`、`sold=19`、`qty=46` 的反例，更新后销量为 65。把同一输入放回 SQLite 仓储方法，原版拒绝扣减并保持 19，植入版接受扣减并变为 65。

这个模型检查的是有界整数范围内的库存条件，数据库事务和并发行为由项目测试检查。模型、命令和重放结果保存在 `analyze/ESBMC/`。

## 缺陷植入与工具比较

五个变体分别从基准副本构造，每次植入一种缺陷。先确认目标测试在基准通过，再运行相同测试检查变体。判定同时核对 JUnit 中的用例数、失败数、错误数、跳过数和具体失败原因，避免把依赖或收集错误当成检出。

| 编号 | 植入内容 | 测试结果 |
|:--------|:-----------------------|:--------------------------|
| INJ-01 | 库存扣减上限多允许一间 | 售满后继续接受预订 |
| INJ-02 | action 直接拼入 SQL | 注入值导致绑定数量错误 |
| INJ-03 | 删除审批移除空值检查 | 缺失申请触发 AttributeError |
| INJ-04 | 通知移除跨店检查 | 他店员工可以读取通知 |
| INJ-05 | 日期改为未定义变量 | 查询触发 NameError |

| 变体 | Pylint | Bandit | 大模型 | ESBMC 补充模型 |
|:--------|:---------|:-----------|:--------|:-------------|
| INJ-01 | 未检出 | 未检出 | 检出 | 检出 |
| INJ-02 | 未检出 | 同位置提示 | 检出 | 不适用 |
| INJ-03 | 未检出 | 未检出 | 检出 | 不适用 |
| INJ-04 | 未检出 | 未检出 | 检出 | 不适用 |
| INJ-05 | E0602 | 未检出 | 检出 | 不适用 |

详细核验的样本统计如下，误报比例按 $FP/(TP+FP)$ 计算。这里的比例反映本次选样结果。

| 工具 | TP | FP | 样本内误报比例 |
|:------------------------|:----:|:----:|:------------:|
| Pylint（植入未定义变量） | 1 | 0 | 0/1 |
| Bandit（自然及植入选样） | 2 | 3 | 3/5 |
| 大模型（自然问题选样） | 5 | 1 | 1/6 |

Pylint 的唯一 TP 是植入 INJ-05 的未定义变量，报告 E0602。名称解析即可确认这类问题，不需要业务语义；而“提前退房后哪几晚应释放”“保留额度如何取整”没有对应规则，只能由需求和测试判断。自然版本没有报告，说明它在本项目主要起低级错误兜底作用。

Bandit 的 3 条 B608 都落在固定片段或白名单，外部值走参数绑定，判为误报；B105 演示密码记为 TP。植入 INJ-02 把 `action` 直接拼入 SQL 后，同一位置的 B608 从“提示”变成可复现的查询错误，因此计入 TP。误报的共同点是工具只识别字符串拼接这一构造，不追踪输入来源；同一位置在自然版和变异版结论不同，正说明告警是线索，数据流和测试才是判定依据。

大模型的自然选样有 5 条经测试确认。订单号碰撞一条经强制碰撞验证判为误报：唯一约束拒绝第二单、事务回滚，调用方收到可重试的 `ConflictError`，重试成功且无重复扣减；该条计入 FP，分母为 6，样本内误报比例为 1/6。植入实验的 5 份单文件回答都命中根因（5/5），回答中的额外主张保留在原始记录里，不并入统计。它擅长联系需求提出跨模块候选，但候选仍需测试确认。

据此，类似项目可先跑 Pylint 和 Bandit 清理明显问题，再用大模型围绕业务规则提候选，由测试和复现裁决；ESBMC 适合把库存数值条件单独形式化，不适合直接扫描整个 Python 项目。表中的误报比例只描述本次选样，不代表工具在全部报告上的比例。

# 软件测试

## 库存测试与覆盖率

\Needspace{10\baselineskip}

| 场景 | 输入或操作 | 预期结果 |
|:-------------|:-------------------------|:-----------------------|
| 可售计算 | 10 间房、维修 1 间、保留 3 间 | 线上上限为 6 |
| 扣减边界 | 恰好售满后再订 1 间 | 后一次失败，库存不变 |
| 数量类型 | 0、负数、布尔、小数、极大整数 | 返回校验错误，库存不变 |
| 渠道区分 | 线上与线下分别扣减、释放 | 更新对应渠道 |
| 日期范围 | 同日、跨日、倒置区间 | 端点正确，倒置被拒绝 |
| 维修与退房 | 远期维修、提前退房、执行工单 | 涉及日期库存同步变化 |
| 保留额度 | 0、房间数上限、非法类型 | 合法值保存，非法值拒绝 |
| 事务回滚 | 释放库存后模拟审计异常 | 已售和占房记录恢复 |

选择 M4 库存作为重点对象，覆盖模型属性、服务校验和 SQLite 仓储。测试按正常值、边界值、异常输入及事务失败组织。

原库存专项测试 52 项通过。加入后续修复并按 CI 范围执行全部业务测试后，M4 语句覆盖为 150/151，即 99.34%；分支覆盖为 27/28，即 96.43%。统计对象是 M4 整个包，执行用例包括库存专项以及调用库存的订单、房态测试。

```powershell
python -m coverage run --branch --source=hotel.m04_inventory `
  -m pytest --ignore=tests/test_ui_runtime.py
python -m coverage report
python -m coverage html
```

CI 分别检查 90% 语句覆盖和 85% 分支覆盖。当前结果超过实验要求的 80%，边界测试数量也超过 10 条。

## 集成测试

集成测试按业务依赖逐步连接模块，使用实际 SQLite 和业务服务，支付与短信连接模拟通道。完整流程为：登录、查询房源价格、下单扣库存、支付确认、通知、排房入住、退房清扫、评价绩效和审计查询，涉及全部十个模块。

| 场景 | 检查内容 | 实际结果 |
|:----------------|:--------------------------|:---------------------|
| 正常预订生命周期 | 订单、库存、房态、通知、绩效、审计 | 各阶段状态符合预期 |
| 通知通道失败 | 支付确认、失败记录、恢复后重试 | 订单确认；重试成功；发送一次 |
| 多晚订单中途失败 | 第二晚售满时第一晚扣减及关联记录 | 整笔事务回滚 |

测试在流程结束时运行 SQLite 外键和完整性检查，结果通过。代码保存在 `tests/test_lab4_integration.py`，原有并发测试继续检查最后一间房竞争和支付、取消同时发生的情况。

## 模糊测试

Atheris 在 WSL 中运行。测试把 ASCII 整数文本传给库存预订方法 `reserve_online`，访问实际 SQLite，并在每次执行后回滚事务。初始语料包括 `1`、`0`、`-1`、`9223372036854775808`，其中大整数是人工准备的边界种子。

原版加载大整数时，在 `conn.execute` 绑定参数处触发：

```text
OverflowError: Python int too large to convert to SQLite INTEGER
```

工具以退出码 77 结束并保存输入。还原基准后重放相同样本，异常再次出现；修复后输入被数量校验拒绝，重放退出码为 0。

| 修复后运行 | 时间 | 执行次数 | 结果 |
|:----------------|:------:|:---------------:|:--------|
| 普通字节变异 | 601 秒 | 207,543,836 | 正常结束 |
| 结构化整数变异 | 181 秒 | 14,346,108 | 正常结束 |
| 结构化计数运行 | 21 秒 | 1,704,335 | 正常结束 |

普通字节变异中，大量输入在解析阶段被拒绝，因此增加整数文本生成器。修正计数后又运行 10 万次：80,985 次解析为整数，其中 54,117 次被业务校验拒绝，26,868 次进入 SQLite 扣减方法。两部分之和与解析数一致。

测试还检查成功扣减的销量增量、销量上限、线上线下字段，以及拒绝后库存保持原值。普通入口和结构化入口共用这些断言。对上限多允许一间的 INJ-01，输入 `3` 会把两间房的销量从 0 改成 3，两个入口均触发断言并保存样本；基准版本均正常结束。此外补充“预订—释放—再预订”序列，检查连续操作后的状态。

长跑使用固定 seed `20261206`、最大输入长度 64。语料和重放记录位于 `analyze/fuzz/`；两个入口的变体自检与最新计数分别位于 `analyze/recheck-20261206/fuzz-mutation-r3/` 和 `fuzz-numeric-counts/`。

# 缺陷定位与修复

本次共修复六类问题。前四类对应的 20 个边界场景在原版失败，修复后通过；保留额度和工单联动另外有 4 项修复前失败。修复均保留对应回归测试。

## 数量和保留额度校验

库存预订原来只检查数量大于 0，释放方法缺少数量校验。小数和布尔值会被接受，负数释放反而增加销量，极大整数会使 SQLite 绑定溢出。四个预订、释放入口现在共用以下校验：

```python
if not isinstance(qty, int) or isinstance(qty, bool) or not 0 < qty <= 2**31 - 1:
    raise ValidationError("间数必须为正整数且不超过 2147483647", field="qty")
```

线下保留额度原来同样缺少类型检查：`1.5` 会写出 8.5 的线上上限，`True` 按 1 保存，字符串触发 `TypeError`。修复后要求为非负整数，排除布尔值，并检查可用房间数及已有销量。两个修复位于 `src/hotel/m04_inventory/service.py`，失败输入均保持库存原值。

## 维修库存更新

直接改变维修状态时，原实现只重算未来 30 天。第 60 天已存在库存记录、维修持续至第 65 天时，远期上限仍为 10，预期应为 9。现在保留短期窗口，同时查询已存在的远期日期，逐项重算；恢复空闲时，上限回到 10。

```sql
SELECT inv_date FROM daily_inventory
WHERE room_type_id = ? AND inv_date > ?
```

另一处问题来自维修工单：工单今天执行后，房间立即进入维修，但库存从工单填写的未来日期开始更新，导致今日仍按旧上限售卖。修复后，立即执行从 `self._clock.today()` 更新至 `repair_until`。相关修改位于 `src/hotel/m07_room/service.py`，测试检查今天和涉及日期的库存。

## 提前退房释放

以线上订单为例：11 月 20 日入住，原定 23 日离店，共 3 晚；11 月 21 日上午提前退房。已使用的 11 月 20 日应继续计为售出，11 月 21、22 日应回到线上可售。测试对线上、线下两个渠道使用同一组参数，线下订单先预置 2 间保留额度，再按 walk-in 流程创建。

原版退房只更新订单状态、房间状态并写审计，库存和占房记录不动。自然版测试在 11 月 21 日的断言得到 1，日志为 `AssertionError: assert 1 == 0`，对象是 `DailyInventory(inv_date=2026-11-21, online_sold=1)`；线下版本同样在 `offline_sold=1` 失败。11 月 22 日的断言因循环在 21 日已失败而未执行。

根因在于库存按下单时的每晚记录扣减，退房没有反向释放：后续房晚既不能再次售出，又仍然占用房量，直到日期自然过去。

修复在同一事务内完成。先确定释放起点，保留入住首晚，再按订单原销售渠道逐晚归还，并删除对应的未来占房记录：

```python
unused_from = max(self._clock.today(), order.check_in_date + timedelta(days=1))
release = (
    self._inventory.release_offline
    if order.sales_channel == "OFFLINE"
    else self._inventory.release_online
)
for item in order.items:
    if item.stay_date >= unused_from:
        release(conn, item.room_type_id, item.stay_date, item.qty)
conn.execute("DELETE FROM occupancy WHERE order_id = ? AND stay_date >= ?", (order_id, unused_from.isoformat()))
```

`max` 保证同日退房时不释放已经使用的首晚；渠道判断避免线上释放写到线下字段。修改位于 `src/hotel/m07_room/service.py`。

| 检查项 | 原版 | 修复后 |
|:--------------------------------|:------------------|:------------------|
| 11 月 20 日（已用首晚）线上销量 | 1 | 1 |
| 11 月 21 日（未使用）线上销量 | 1，测试断言失败 | 0 |
| occupancy 记录 | 未删除 | 仅保留 2026-11-20 |

同一测试在修复后两个渠道均通过，日志分别保存在 `natural-red.xml` 与 `natural-green.xml`。相邻测试覆盖同日退房（不释放首晚）、正常离店日、晚退房（没有可释放房晚）和审计异常回滚；回滚后三晚销量都恢复为 1。occupancy 查询只剩入住首晚，重复退房返回冲突错误且销量保持 1。原订单金额不变，退款仍按支付规则单独处理。

## 日期区间检查

库存区间查询原来直接按日期差循环，倒置区间返回空列表。现在在 `list_between` 入口检查 `end < start`，返回字段为 `end` 的校验错误。同日查询仍返回一条记录，非法输入不会创建库存行。

## 回归结果

修复后的完整业务回归为 204 项通过，Pylint 得分 10.00/10。原版失败、修复后通过及相邻场景的日志分别保存在 `records/current/` 和 `records/recheck-20261206/`。库存上限、实际销量、订单状态和事务回滚均由断言检查。

# 持续集成与复现

## GitHub Actions

工作流在推送 `main`、`lab4`、向 `main` 发起 Pull Request 或手动触发时执行。Linux 任务运行全部业务测试和覆盖率检查，Windows 任务运行 18 个 Tk 场景；Atheris 在 Linux 运行 60 秒。各任务通过 `always()` 上传结果，便于查看失败日志。完整配置见附录。

提交 `6abbbd9` 的运行 [47774215017](https://github.com/ruzhai/software-engineering-labs/actions/runs/47774215017) 三个任务成功：业务测试 204 项通过，界面测试 18 项通过，模糊冒烟运行 60 秒。该运行的 JUnit、覆盖率和模糊日志保存在 `records/improvement-20261207/ci-47774215017/`，覆盖率为 150/151 与 27/28，与正文一致。

![运行总览：工作流 Lab4 CI、push 触发、提交 6abbbd9，三个任务均为绿色对勾](../../process/lab4/records/improvement-20261207/screenshots/ci-47774215017-overview.png){width=78%}

![业务任务步骤：从检出、安装到运行测试和上传结果均已完成。步骤图标为浅色主题的中性灰色样式，任务通过状态以上图的绿色对勾为准](../../process/lab4/records/improvement-20261207/screenshots/ci-47774215017-business-steps.png){width=42%}

## 安装和结果复现

提交包包括报告、项目源码、分析结果和测试记录。项目目录保留 CI 所需工具与模糊语料；基准代码归档用于还原缺陷版本。

独立安装检查在新虚拟环境中完成：程序从 `site-packages` 导入，数据库建立 27 张表，注册、登录通过。无 Git 的解压包验收中，204 项业务测试通过，库存覆盖率为 99.34%/96.43%，大整数种子复现原版异常，五个植入案例均验证成功。

后续工具修改分别经过业务回归、超时清理测试、双入口模糊自检和最终包五案复跑检查。对应环境、版本和命令保存在各次运行的元数据中。基本复现命令如下，在提交包的 `project/` 下运行：

```powershell
python -m pip install -e ".[dev,lab4]"
python -m pytest --ignore=tests/test_ui_runtime.py
python ../test/tools/lab4/run_mutations.py --project-root . `
  --evidence-root ../analyze --baseline-archive ../analyze/baseline-src.tar.gz
```

# 大模型使用与总结

本次使用大模型辅助安装环境、分析代码、编写测试、定位修复和整理报告。我提出实验范围及保留过程说明的要求，运行结果再通过源码、测试和日志核对。候选清单中的断言用途、SQL 输入来源等问题，仍需结合调用关系判断；订单号碰撞已通过强制碰撞复现，判为误报。

这次实验最直接的观察是：原有 166 项测试通过，补充非法数量、远期维修和提前退房场景后，仍然能找到遗漏。测试设计需要覆盖业务边界和操作组合。将失败输入保留为回归用例后，修复是否有效也更容易确认。

静态检查、业务分析、模糊输入和回归测试分别提供了不同线索。当前覆盖重点是库存数量及其与订单、房态的关系，后续可以扩展到金额、改期和维修操作组合。个人操作记录按 `docs/process/lab4/用户体验与复盘.md` 中的观察点继续补充。

# 参考资料与证据

- 实验说明：《实验四：软件分析、测试与修复》；项目需求位于 `docs/requirements/requirements.md`，运行日志与结果见 `docs/process/lab4/evidence-index.md`。
- 工具文档：[Pylint](https://pylint.readthedocs.io/en/latest/user_guide/usage/output.html)、[Bandit](https://bandit.readthedocs.io/en/latest/)、[coverage.py](https://coverage.readthedocs.io/en/latest/branch.html)、[Atheris](https://github.com/google/atheris)、[ESBMC](https://esbmc.github.io/docs/python/usage/) 和 [GitHub Actions](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)。
- 分析分类见 `analyze/` 下各工具目录，植入结果见 `analyze/recheck-20261206/unified-matrix.json`，五份模型回答见同目录的 `llm/`。

\clearpage
\appendix

# CI 工作流完整配置

以下内容与项目的 `.github/workflows/ci.yml` 一致。

```yaml
name: Lab4 CI

# 触发条件：推送到 main/lab4、向 main 发 PR、手动运行
on:
  push:
    branches: [main, lab4]
  pull_request:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read

jobs:
  business-tests:
    name: Business tests (Linux)
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - name: Checkout repository
        uses: actions/checkout@v7.0.1

      - name: Set up Python
        uses: actions/setup-python@v7.1.0
        with:
          python-version: "3.12"
          cache: pip

      - name: Install project
        run: |
          python -m pip install --upgrade pip
          python -m pip install -e ".[dev,lab4]"

      # Tk 场景在无桌面的 Linux 上不稳定，单独放到 Windows 任务
      - name: Run business tests
        run: |
          mkdir -p artifacts
          python -m coverage run --branch --data-file=artifacts/.coverage \
            --source=hotel.m04_inventory -m pytest --ignore=tests/test_ui_runtime.py -ra --tb=short \
            --junitxml=artifacts/junit-business.xml
          python -m coverage report --data-file=artifacts/.coverage --fail-under=90
          python -m coverage xml --data-file=artifacts/.coverage -o artifacts/coverage.xml
          python -m coverage json --data-file=artifacts/.coverage -o artifacts/coverage.json
          python tools/lab4/check_coverage.py artifacts/coverage.json

      - name: Upload JUnit results
        if: always()
        uses: actions/upload-artifact@v7.0.2
        with:
          name: junit-business
          path: artifacts/
          if-no-files-found: warn

  ui-tests:
    name: Tk UI tests (Windows)
    runs-on: windows-latest
    timeout-minutes: 20
    steps:
      - name: Checkout repository
        uses: actions/checkout@v7.0.1

      - name: Set up Python
        uses: actions/setup-python@v7.1.0
        with:
          python-version: "3.12"
          cache: pip

      - name: Install project
        shell: bash
        run: |
          python -m pip install --upgrade pip
          python -m pip install -e ".[dev]"

      # 每个 Tk 场景在独立子进程中运行；实际验证 runner 的 Tk 能力
      - name: Run Tk UI scenarios
        shell: bash
        run: |
          mkdir -p artifacts
          python -m pytest tests/test_ui_runtime.py -ra --tb=short \
            --junitxml=artifacts/junit-ui.xml

      - name: Upload JUnit results
        if: always()
        uses: actions/upload-artifact@v7.0.2
        with:
          name: junit-ui
          path: artifacts/
          if-no-files-found: warn

  fuzz-smoke:
    name: Atheris smoke (Linux)
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@v7.0.1
      - uses: actions/setup-python@v7.1.0
        with:
          python-version: "3.12"
      - name: Install fuzzer
        run: python -m pip install atheris==3.1.0
      - name: Replay regression seed and fuzz for 60 seconds
        run: |
          mkdir -p artifacts/fuzz
          python tools/lab4/fuzz_inventory.py analyze/fuzz/corpus \
            -max_total_time=60 -seed=20261206 -max_len=64 \
            -artifact_prefix=artifacts/fuzz/ > artifacts/fuzz.stdout.txt 2> artifacts/fuzz.stderr.txt
      - name: Upload fuzz evidence
        if: always()
        uses: actions/upload-artifact@v7.0.2
        with:
          name: fuzz-smoke
          path: artifacts/
```
