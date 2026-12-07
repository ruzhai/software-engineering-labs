---
title: "实验四：软件分析、测试与修复"
subtitle: "酒店预订管理系统"
author: "曹继贤 · 241220031"
date: "2026 年 12 月 7 日"
lang: zh-CN
---

# 实验概况

本次实验继续使用前三次实验完成的酒店预订管理系统。系统采用 Python 3.12、Tkinter 和 SQLite，按 M1—M10 划分账号、房源、定价、库存、订单、支付、房态、评价、审计和通知等模块，支付和短信使用模拟通道。

实验三结束时，项目已经有一批测试。本次在此基础上增加代码分析、覆盖率检查、集成测试、模糊测试和持续集成，再根据发现的问题修改代码。

本次主要完成了以下工作：

1. 使用 Pylint、Bandit 和大模型检查代码，核对真实问题与误报。
2. 在项目副本中植入五种缺陷；除静态工具外，让五个独立空白上下文分别审查一个变异文件，核对检出结果。
3. 以 Pylint、Bandit 和大模型完成三种分析，另外尝试用 ESBMC 检查库存规则。
4. 为库存模块补充边界测试，测量语句和分支覆盖率；连接十个模块测试完整业务流程。
5. 使用 Atheris 生成输入，为库存扣减增加业务不变量断言，保存并重放异常样本。
6. 修复六类问题，通过 GitHub Actions 自动执行测试，并验证提交包在没有 `.git` 时仍能复现。

# 实验准备与环境

## 版本与数据准备

分析从提交 `7f15722` 开始。实验中的原版代码、植入缺陷的副本和修复后的代码分别保存。植入实验每次只修改一种问题，方便判断工具报告和测试失败对应的原因。

测试使用独立的临时 SQLite 数据库。涉及取消截止时间、入住日期等条件时，通过 `FakeClock` 设置时间，测试可以直接到达边界。每次运行的命令、退出码、日志和源码哈希由 `run_evidence.py` 保存，后续可以查到当时运行的具体版本。

## 工具环境

| 环境或工具 | 版本 | 用途 |
|:-----------------|:------:|:-----------------|
| Windows Python | 3.12.10 | 运行程序及测试 |
| pytest | 9.2.0 | 编写和执行测试 |
| Pylint | 4.1.5 | 静态代码检查 |
| Bandit | 1.9.4 | Python 安全规则检查 |
| coverage.py | 7.18.0 | 语句和分支覆盖率 |
| Black | 26.10.1 | 代码格式检查 |
| WSL Ubuntu Python | 3.12.3 | 运行模糊测试 |
| Atheris | 3.1.0 | 覆盖引导的模糊测试 |
| ESBMC / Z3 | 8.8.0 / 4.13.3 | 库存模型验证 |

WSL 中补装了 Python 虚拟环境支持，并为模糊测试创建独立环境。项目本身仍使用原有的 Python 运行环境。

实验开始时，原有 166 项测试全部通过。补充边界测试后，有 20 个场景在原版上失败。修复后这些场景通过。本轮又补充保留额度和维修工单联动测试，修复前 4 项失败、修复后通过；另加提前退房同日、正常、晚退房和事务回滚 4 项。最终业务回归项数和 CI 结果以后文记录为准。

## 要求与报告对应

| 课程要求 | 位置 | 完成情况 | 主要证据 |
|:--------------------|:-------|:--------------------------------|:------------------------------|
| 三种分析工具 | 3.1–3.3 | Pylint、Bandit、大模型；ESBMC 直接分析超时，按允许路线增加 Bandit 作为第二种静态工具 | `analyze/` 各工具目录 |
| 植入与 TP/FP | 3.4、3.5 | 5 个变体；自然 5 TP/1 FP，植入根因命中 5/5 | `unified-matrix.json`、`mutant_true_positive.json` |
| 单元测试与覆盖率 | 4.1 | 库存专项 52 项；语句 150/151，分支 27/28 | `records/improvement-20261207/ci-47774215017/junit-business/coverage.json` |
| 集成测试 | 4.2 | 10 个模块、3 条完整流程 | `tests/test_lab4_integration.py` |
| 模糊测试 | 4.3 | 原版大整数退出 77，修复后拒绝；两个入口均能发现超卖变体 | `analyze/fuzz/`、`fuzz-mutation-r3/` |
| CI 与截图 | 6 | 业务 204 项、界面 18 项、冒烟 60 秒；运行 `47774215017` | `ci.yml`、`improvement-20261207/ci-47774215017/` |
| 缺陷修复（≥3） | 5 | 6 类问题，204 项业务回归通过 | `natural-red.xml`、`natural-green.xml` |

# 软件分析

## Pylint 与 Bandit

Pylint 检查使用项目已有配置。Bandit 扫描生产代码并输出 JSON，主要命令如下：

```powershell
python -m pylint src --output-format=json
python -m bandit -r src -f json
```

Pylint 在原版代码上没有报告问题。Bandit 共报告 19 条，分布如下：

| 规则 | 数量 | 主要内容 |
|:------|:---:|:----------------------|
| B101 | 14 | 使用 assert |
| B608 | 3 | 字符串构造 SQL |
| B112 | 1 | 捕获异常后继续执行 |
| B105 | 1 | 代码中存在密码字符串 |

按照实验要求，每个工具最多选择五条报告详细核验。本次优先选择不同规则和不同影响的报告。核验时结合调用方、输入来源和测试结果判断，结果分别写入 `true_positive.json` 和 `false_positive.json`。

Bandit 的 SQL 报告比较有代表性。原版审计查询会拼接角色对应的查询范围，这部分来自代码中的固定片段；外部传入的 `action` 和 `limit` 使用参数绑定。沿调用关系检查后，这条报告在原版中判为误报。后来植入缺陷时，将 `action` 直接拼进 SQL。现有测试日志显示查询以 SQLite `Incorrect number of bindings supplied` 失败：注入值被当作 SQL 语法处理，注释掉了原来的 `LIMIT` 占位符，导致绑定数量不一致。这证明输入进入了 SQL 结构，但本次没有构造出成功返回越权记录的执行路径，因此只按“直接拼接导致查询报错”陈述后果。

两次扫描都出现了 B608，说明工具能够提示值得检查的位置。判断漏洞是否成立，还需要确认拼接内容来自哪里，以及输入能否改变查询结果。植入版本的 B608 仍落在原第 32 行，自然版本同一位置也有这条告警，因此不能写成“工具识别了新增注入行”，只能记为同点提示；INJ-02 的测试也只支持“注入值进入 SQL 结构并导致查询报错”，不能写成已证明可利用性。

另外三条选中的 B608 误报分别来自固定片段作用域、固定白名单删除语句和固定表名计数。种子脚本中的演示密码是真实检出，但严重程度取决于环境：本地演示可接受，若进入生产或使用真实凭据则必须移除，因此记为“环境限定 TP”，不再按误报处理。B101 和 B112 留在待核验清单：前者需要检查关闭断言后的实际影响，后者需要检查异常是否在其他位置留下记录。

## 大模型辅助分析

大模型用于阅读业务代码和需求，重点检查库存变化、日期范围、权限和事务。提供给模型的要求包括代码位置、触发条件、预期结果、实际结果和复现方法。提示词及分析内容保存在 `analyze/LLM/`。

本次核验了六类问题：库存数量校验、远期维修库存更新、提前退房释放、倒置日期区间、线下保留额度类型校验，以及维修工单执行的库存联动。针对这些候选补充测试后，前四类在修复前出现对应失败；后两类在本轮复核中发现，修复前后证据单独保存在 `records/recheck-20261206/`。按“每工具最多五条”的取样口径，前五类进入大模型 TP 记录；维修工单联动只保留在修复清单与测试中，不重复占用取样名额。

订单号候选的原话是：订单号由秒级时间戳加随机后缀组成，同一秒内大量下单时“碰撞概率低但未显式重试”，并注明“数据库唯一约束可兜底”。强制碰撞测试验证了这一点：第二条插入被 `orders.order_no` 唯一约束拒绝，事务回滚，调用方收到 `ConflictError`（订单提交冲突，请重试）；恢复生成器后同一请求号重试成功，订单号不同，库存没有重复扣减。按当前允许调用方重试的业务约定，该候选未体现功能错误，因此判为误报。复现脚本与结果见 `tools/lab4/verify_order_no_collision.py` 与 `records/improvement-20261207/order-no-collision/`。

另外做了一组变异体识别实验。五种已植入缺陷分别放入一个独立空白上下文，每次只提供该文件的完整源码，不告知缺陷位置和数量，也不允许访问仓库。五份原始回答均命中对应根因（high confidence，植入根因命中 5/5），提示词、输入哈希、原始回答和逐项判定保存在 `analyze/recheck-20261206/llm/`，五案汇总在 `mutant_true_positive.json`。这不是盲测：模型知道“文件可能有问题”，但不知道具体植入点；额外提出的主张不并入 TP/FP 统计，其中部分已被调用链或数据库约束否定。

## 形式化工具尝试与替代方案

实验要求允许在项目规模、语言或特性使形式化工具难以使用时，增加一种静态分析工具。本次软件分析采用 Pylint、Bandit 和大模型三条路线。其中 Pylint 检查一般代码问题，Bandit 补充安全规则检查。

形式化方面，首先尝试用 ESBMC 直接分析 Python 代码，但工具在源码转换阶段超时。这次尝试没有得到项目代码的验证结果，因此按要求采用第二种静态分析工具完成分析。

随后抽取库存扣减中的判断和更新规则，用 C 代码表示，检查给定数量范围内是否会出现超卖。工具找到的反例又在实际 SQLite 代码中进行了重放。这项工作作为补充实验保留，用来理解约束、断言和反例。

模型变量包括可售上限 `limit`、已售数量 `sold` 和本次购买数量 `qty`，取值约束为：

$$
0 \le limit \le 100,\quad 0 \le sold \le limit,\quad 1 \le qty \le 100
$$

对应的更新与断言为：

```c
if (sold + qty <= limit) sold += qty;
assert(sold >= 0 && sold <= limit);
```

正确条件验证通过。把条件改为 `sold + qty <= limit + 1` 后，工具给出反例：上限为 64、已售 19、购买 46，更新后已售变为 65。

将这组数据放回实际 SQLite 仓储方法，原版拒绝购买并保持已售 19，植入版接受购买并变成 65，与模型结果一致。

C 模型保留了库存判断和加法更新，省略了数据库访问、事务和并发过程。它与原代码之间的联系通过这组反例重放检查；完整的行为等价性尚未验证。因此，这项结果只用于说明库存条件的数值性质，项目分析部分按前述三工具方案完成。模型源码、命令和反例保存在 `analyze/ESBMC/`。

## 主动植入缺陷

五种缺陷分别在独立副本中执行，每个副本都配有能够检查相应后果的测试。判定不再只看进程返回码，而是要求：基准目标测试通过；变异体只执行该目标测试；`errors=0`、`skipped=0`；失败文本与记录的症状一致。任一条件不满足都记为基础设施错误，整轮失败。另用不存在的测试节点做自检，pytest 返回 4 且 JUnit 中找不到目标，脚本判为执行错误而不是检出。

| 编号 | 植入内容 | 测试观察到的结果 | Pylint | Bandit | 空白上下文 LLM | ESBMC |
|:------|:-----------------|:-----------------------|:------:|:------:|:----------|:----------|
| INJ-01 | 库存上限多允许一间 | 售满后还能继续预订 | 未检出 | 未检出 | 检出 | 模型内检出 |
| INJ-02 | action 直接拼接 SQL | SQLite 绑定数错误，注入值进入 SQL | 未检出 | 同点提示 | 检出 | 不适用 |
| INJ-03 | 移除删除申请的空值检查 | 缺失申请触发 AttributeError | 未检出 | 未检出 | 检出 | 不适用 |
| INJ-04 | 移除通知的跨店检查 | 他店员工可以读取通知 | 未检出 | 未检出 | 检出 | 不适用 |
| INJ-05 | 日期变量改为未定义变量 | 查询触发 NameError | E0602 | 未检出 | 检出 | 不适用 |

INJ-02 的 B608 在自然版本同一位置也存在，因此只记为同点提示。INJ-03 的实际症状是未捕获的 `AttributeError`，不是业务层 `DID NOT RAISE`；预期症状已按真实运行结果修正。完整逐格记录见 `analyze/recheck-20261206/unified-matrix.json`，比较模式区分自然版本、变异版本和安全规则提示。

## 工具比较

误报比例按所选报告中的 `FP / (TP + FP)` 计算：

| 工具 | TP | FP | 样本内误报比例 | 本次观察 |
|:----------|:---:|:---:|:-------------:|:---------------------------------------------|
| Pylint | 1 | 0 | 0/1 | 能发现未定义变量，业务条件错误仍需其他检查 |
| Bandit | 2 | 3 | 3/5 | B608 提示构造点（三条均为固定片段或固定表名/列名），B105 检出演示密码；前者受输入来源影响，后者严重度依环境 |
| 大模型（自然问题取样） | 5 | 1 | 1/6 | 能联系需求提出跨模块候选；碰撞经强制复现判为误报，候选仍需测试确认 |
| 大模型（变异体，另列） | 5 | — | — | 植入根因命中 5/5；不是盲测，额外主张未核验，不计 FP 率 |

表中大模型自然取样为五条经测试确认的问题；订单号碰撞一条经强制碰撞验证判为误报，计入 FP，因此该工具分母为 6，样本内误报比例为 1/6。植入根因命中 5/5 单独记录，不与自然取样混算。数字来自少量选样，适合说明本次核验情况。

Pylint 的唯一 TP 是植入 INJ-05 的未定义变量，报告 E0602。名称解析即可确认这类问题，不需要业务语义；而“提前退房后哪几晚应释放”“保留额度如何取整”没有对应规则，只能由需求和测试判断。自然版本没有报告，说明它在本项目主要起低级错误兜底作用。

Bandit 的 3 条 B608 都落在固定片段或白名单，外部值走参数绑定，判为误报；B105 演示密码记为 TP。植入 INJ-02 把 `action` 直接拼入 SQL 后，同一位置的 B608 从“提示”变成可复现的查询错误，因此计入 TP。误报的共同点是工具只识别字符串拼接这一构造，不追踪输入来源；同一位置在自然版和变异版结论不同，正说明告警是线索，数据流和测试才是判定依据。

大模型的自然选样有 5 条经测试确认。订单号碰撞一条经强制碰撞验证判为误报：唯一约束拒绝第二单、事务回滚，调用方收到可重试的 `ConflictError`，重试成功且无重复扣减；按允许调用方重试的约定，该候选未体现功能错误，计入 FP，分母为 6，样本内误报比例为 1/6。植入实验的 5 份单文件回答都命中根因（5/5），回答中的额外主张保留在原始记录里，不并入统计。它擅长联系需求提出跨模块候选，但候选仍需测试确认。

据此，类似项目可先跑 Pylint 和 Bandit 清理明显问题，再用大模型围绕业务规则提候选，由测试和复现裁决；ESBMC 适合把库存数值条件单独形式化，不适合直接扫描整个 Python 项目。表中的误报比例只描述本次选样，不代表工具在全部报告上的比例。

## 判定与复现补强

这一轮复核把“工具有没有说话”和“实验是否真的成立”分开记录。

**变异体判定。** `run_mutations.py` 先还原基准源码，确认目标测试在基准通过；再注入一种缺陷，只执行同一目标测试。JUnit 必须恰好包含一个用例，失败数为一、错误和跳过为零，且失败文本包含登记的症状。基准目标缺失、变异后找不到目标、测试收集失败，都进入 `infrastructure_error`，整轮返回非零。额外用不存在的测试节点自检：pytest 退出 4、JUnit 目标数为 0，脚本判为执行错误。结果写入 `records/recheck-20261206/mutations/summary.json`。

**模糊测试断言。** 原 harness 只把未捕获异常当失败，因此“多卖一间但不报错”的 INJ-01 不会被发现。现在数量文本入口 `fuzz_inventory.py` 与结构化整数入口 `fuzz_numeric.py` 共用同一个 `check_reservation`：每次成功扣减要求已售恰好增加 qty 且不超过上限、上限不变、线下计数不变；被拒绝或业务校验失败时库存行必须完全不变；另加入预订-释放-再预订序列。用固定种子 `oversell-3` 分别对两个入口运行基准和 INJ-01 变异体，四组结果全部符合预期：两个基准退出 0 且无失败产物，两个变异体退出 77、出现 AssertionError 并保存样本 `3`。断言比较值为 `(2,0,0,0)` 到 `(2,3,0,0)`。日志和样本在 `analyze/recheck-20261206/fuzz-mutation-shared/`，上一轮单入口记录 `fuzz-mutation/` 保留不动。把共用函数改为返回明确结果后，又用同一变异体复跑两个入口，结果仍为双双 verified，记录在 `fuzz-mutation-r3/`；10 万次结构化输入计数为 `parsed_integer=80985`、`business_rejections=54117`、`sqlite_attempts=26868`，三者相加一致，无效数量不再计入 SQL 尝试，原始输出在 `fuzz-numeric-counts/`。

**证据身份。** `run_evidence.py` 除生产源码外，还记录测试、工具脚本、`pyproject.toml`、CI 工作流和模糊 harness 的 SHA-256，以及 Python 路径、依赖版本、Git 提交或基准归档哈希、工作区状态和实际命令。历史记录不覆盖，新结果统一放在 `records/recheck-20261206/`。超时处理改为终止整个进程树：Windows 优先把进程加入 Job Object 后整体终止，失败再回退 `taskkill /F /T`，并记录其返回码、输出或异常；等待管道关闭也有时间上限，超时输出中写入 `EVIDENCE RUNNER CLEANUP` 诊断。POSIX 用进程组 SIGKILL。验收测试让父进程派生一个延迟写文件的孙进程，超时后孙进程未能写入即通过；测试保存在 `tools/lab4/test_process_tree_timeout.py`，本轮连续两次通过。

# 软件测试

## 库存测试与覆盖率

选择 M4 库存作为重点测试对象，范围包括 `model`、`service` 和 `repository`。模型属性使用独立单元测试，业务方法连接临时 SQLite 库检查数据变化。

测试按正常值、边界值和异常输入组织，主要场景如下：

| 测试类别 | 代表输入或操作 | 预期结果 |
|:---------|:--------------------|:--------------------|
| 可售计算 | 房间 10 间、维修 1 间、保留 3 间 | 线上上限为 6 |
| 保留额度 | 0、等于房间数、超过上限、负数 | 合法值保存，非法值拒绝 |
| 扣减边界 | 恰好售满后再订一间 | 后一次失败，已售数量保持不变 |
| 数量校验 | 0、负数、布尔、小数、极大整数 | 返回字段校验错误 |
| 渠道区分 | 线上与线下分别扣减、释放 | 更新原销售渠道的额度 |
| 事务回滚 | 释放后模拟异常 | 已提交的库存保持原值 |
| 日期范围 | 单日、跨日、结束早于开始 | 日期端点正确，倒置区间拒绝 |
| 维修与退房 | 远期维修、提前退房、工单实际开始日 | 涉及日期的库存同步更新 |
| 保留额度类型 | 0、布尔、小数、字符串、越界整数 | 仅非负整数接受，失败不改库 |

专项测试共 52 项通过。补充本轮修复后，按 CI 相同范围运行全部业务测试，M4 语句覆盖 150/151，达到 99.34%；分支覆盖 27/28，达到 96.43%。HTML 报告可以定位未覆盖语句和分支，JSON、XML 和原始覆盖数据也一并保留。

```powershell
python -m coverage run --branch --source=hotel.m04_inventory -m pytest <测试范围>
python -m coverage report -m
python -m coverage html
```

覆盖率统计使用 M4 整个包，执行范围包括库存用例及调用库存的订单、房态场景。CI 中分别检查 90% 语句和 85% 分支的目标。

## 集成测试

集成测试沿业务流程逐步连接各模块，服务、仓储和数据库使用实际实现，支付与短信沿用项目的模拟通道。

两条完整流程分别测试通知正常和发送失败：

> 登录 → 查询房源和价格 → 下单扣库存 → 支付确认 → 通知 → 排房入住 → 退房打扫 → 评价绩效 → 查询审计日志。

这条流程包含全部十个模块。测试在各阶段检查订单状态、库存数量、房间状态、通知记录、评价、绩效及审计动作。通知失败场景中，订单仍确认成功；通道恢复后重试成功，最终只发送一条通知。

另一条场景检查多晚订单中途失败：第二晚没有库存，第一晚的扣减随事务回滚，订单、明细、请求号、支付和通知表均没有留下本次提交的数据。三个场景均通过，数据库外键和完整性检查也通过。

项目原有的并发测试继续参加回归，覆盖抢最后一间房、争用同一实体房间，以及支付与取消同时发生等情况。

## 模糊测试

Atheris 在 WSL 中运行，测试入口为 `InventoryService.reserve_online`。输入字节转换为 ASCII 整数文本，传入实际业务方法和 SQLite。每次执行后回滚事务，使后续输入从同一库存状态开始。

初始语料包含 `1`、`0`、`-1` 和 `9223372036854775808`。最后一个值用于检查超出 SQLite 整数范围的情况。测试将业务校验异常作为正常拒绝，其他异常交给工具记录。

原版加载大整数样本时触发：

```text
OverflowError: Python int too large to convert to SQLite INTEGER
```

调用路径为库存服务到仓储中的 `conn.execute`。Atheris 以退出码 77 结束并保存样本。重建原版后，单独重放相同输入仍能复现；修复后返回业务校验错误，重放退出码为 0。这次异常由人工准备的边界种子触发。

修复后进行了多轮运行：

| 运行 | 时间 | 执行次数 | 结果 |
|:-------------|:------:|:----------:|:----------------------|
| 普通字节变异 | 601 秒 | 207,543,836 | 正常结束 |
| 结构化整数变异 | 181 秒 | 14,346,108 | 正常结束 |
| 结构化输入计数 | 21 秒 | 1,704,335 | 正常结束，保存业务计数 |

普通字节变异中有大量输入在文本解析时被拒绝，因此又加入整数文本生成器，让更多输入进入业务方法。计数运行最后一次输出记录了 1,700,000 次调用，其中 1,364,651 次解析为整数，451,541 次执行到 SQLite 扣减，913,110 次被业务校验拒绝。这组数据能说明输入实际走到了哪些位置。

运行使用固定 seed `20261206`，最大输入长度为 64。日志、输入语料、失败样本和重放脚本保存在 `analyze/fuzz/`。本次覆盖的入口主要是库存数量输入，后续可以继续扩展日期、金额和订单操作序列。

复核时发现，只监视异常会漏掉“多卖但不报错”。因此 harness 增加业务不变量，并用已有的 INJ-01 超卖变异体自检：基准运行 0 退出，变异体在 `oversell-3` 种子下退出 77，保存失败样本，说明断言确实能抓住超卖而不是只抓崩溃。该补充结果单独保存在 `analyze/recheck-20261206/fuzz-mutation/`，不覆盖前述长跑记录。

# 缺陷定位与修复

## 库存数量校验不完整

库存服务的预订方法原来只检查数量是否小于等于 0，释放方法缺少对应检查。这样会接受布尔值和小数；释放负数时，已售数量反而增加；极大整数则在绑定 SQL 参数时抛出溢出异常。

修复时统一四个预订、释放入口的校验，数量范围与订单模块保持一致：

```python
if not isinstance(qty, int) or isinstance(qty, bool) or not 0 < qty <= 2**31 - 1:
    raise ValidationError("间数必须为正整数且不超过 2147483647", field="qty")
```

测试覆盖线上和线下两种渠道。调用失败后再次读取库存，确认数量没有变化。大整数样本也加入模糊测试的重放检查。

## 维修重算遗漏远期库存

房间转维修时，原实现只重算未来 30 天。若第 60 天已经建立库存记录，再登记持续到第 65 天的维修，远期记录仍保留旧上限。

复现时先建立第 60 天库存，上限为 10；随后将一间房转为维修，预期上限降为 9，原版实际仍为 10。

修复后，短期窗口照常重算，再查询已经存在的远期库存日期并逐项更新：

```sql
SELECT inv_date FROM daily_inventory
WHERE room_type_id = ? AND inv_date > ?
```

这样既能更新远期记录，也避免为一个很远的日期创建中间所有日期。测试同时检查维修时降为 9、修复回空闲后恢复为 10。

## 提前退房未释放未用房晚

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

## 倒置日期区间静默返回空列表

库存区间查询原来直接按日期差循环。结束日期早于开始日期时，循环不执行，最终返回空列表，调用方难以区分输入错误与没有数据。

修复在入口检查日期顺序：

```python
if end < start:
    raise ValidationError("结束日期不能早于开始日期", field="end")
```

对应测试检查倒置区间返回校验错误，同日查询仍正常返回一条记录。

## 线下保留额度接受非整数

`set_offline_reserved` 原来只判断 `reserved < 0`。临时库复现：传入 `1.5` 后写入了 `online_limit=8.5`、`offline_reserved=1.5`；传入 `True` 被当成 1 保存；传入字符串则在下游比较时抛 `TypeError`。

修复与数量入口保持一致：必须是 `int`、排除 `bool`、范围 `0..2^31-1`，错误字段为 `reserved`。测试覆盖 0 合法、布尔/小数/字符串/越界拒绝，并确认失败后库存行逐字段不变。

## 维修工单执行未从实际开始日重算

直接改房态时会从今天重算库存；但 `execute_work_order` 立即把房间置为维修后，只从工单的 `involved_date` 开始重算。复现：今天上限 10，工单涉及日期为今天加 3 天，今天执行维修到加 5 天，房间已变维修中，今天缓存上限仍为 10，实际可售已是 9。

修复后，立即执行统一从 `self._clock.today()` 重算到 `repair_until`。排期执行仍未实现自动到达日期再执行，这一业务边界在报告中明确保留。测试同时检查今天、涉及日期和修复结束后的恢复。

## 修复结果汇总

前四类问题对应的 20 个参数化场景在原版上失败，修复后全部通过；保留额度和工单联动另有 4 项在修复前失败、修复后通过。提前退房补充了同日、正常退房日、晚退房和释放后异常回滚场景。主要结果如下：

| 问题 | 修复前 | 修复后 |
|:-----------|:--------------------------|:--------------------------|
| 非法库存数量 | 接受非法值、反增销量或抛出溢出异常 | 业务入口统一拒绝，库存保持原值 |
| 远期维修库存 | 第 60 天上限仍为 10 | 维修时为 9，修复后恢复为 10 |
| 提前退房 | 后续两晚继续占库存 | 按原渠道归还，保留已用晚次 |
| 倒置日期区间 | 返回空列表 | 返回日期字段错误 |
| 线下保留额度 | 小数/布尔入库，字符串崩溃 | 仅非负整数接受，失败不改库 |
| 工单立即执行 | 今日库存不随维修变化 | 从实际开始日重算到修复日 |

修复前后日志分别保存在 `natural-red` 和 `natural-green` 记录中，本轮新增结果在 `records/recheck-20261206/`。修复完成后执行完整回归、格式检查和静态检查，本地业务测试 204 项通过，Pylint 得分 10.00/10；最终 CI 的业务测试同样为 204 项。

# 持续集成

项目使用 GitHub Actions。向 `main`、`lab4` 推送代码，或向 `main` 发起 Pull Request 时触发，也可以手动运行。

业务测试放在 Linux，Tk 界面测试放在 Windows，并继续采用每个场景独立进程的方式。另设一个 Linux 任务进行 60 秒 Atheris 冒烟测试。每个任务上传日志或 JUnit 等结果，方便查看失败原因。

提交 `6abbbd9` 对应的[运行 47774215017](https://github.com/ruzhai/software-engineering-labs/actions/runs/47774215017) 三个任务均成功：

| 任务 | 结果 |
|:----------------------------|:---------------------------------------|
| Linux 业务测试 | 204 项通过 |
| Windows Tk 界面测试 | 18 项通过 |
| Atheris 冒烟测试 | 运行完成 |

业务任务的 JUnit、覆盖率 JSON/XML 和本轮 Atheris 日志保存在 `records/improvement-20261207/ci-47774215017/`，覆盖率为 150/151 与 27/28，与正文一致。提交 `3679453` 的后续运行 `47785559876` 同样三项通过，业务 204 项、界面 18 项、冒烟 60 秒；该运行只涉及分析记录与文档，未另存截图与产物。下图截图取自带有完整产物的 `47774215017`。

\begin{center}
\includegraphics[width=0.66\textwidth]{../../process/lab4/records/improvement-20261207/screenshots/ci-47774215017-overview.png}

图 1：运行总览，工作流 Lab4 CI、push 触发、提交 6abbbd9，三个任务均为绿色对勾
\end{center}

\begin{center}
\includegraphics[width=0.34\textwidth]{../../process/lab4/records/improvement-20261207/screenshots/ci-47774215017-business-steps.png}

图 2：业务任务步骤，从检出、安装到运行测试和上传结果均已完成
\end{center}

工作流完整配置如下。业务任务同时检查覆盖率，并保存 XML 和 JSON；上传步骤设置为 `always()`，失败时也能查看已有结果。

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

# 构建与安装检查

从 Git 导出源码，在全新虚拟环境中安装，再从独立目录导入程序。导入路径位于新环境的 `site-packages`，数据库建立了 27 张表，注册和登录检查通过。

提交包按要求包含 `project/`、`analyze/`、`test/` 和报告。复核前的包有两个路径问题：工具放在 `test/tools/lab4/` 时，`ROOT = parents[2]` 指向 `test/`；CI 却从 `project/` 调用 `tools/lab4/`，而包内没有该目录。现在 `project/` 保留 CI 所需的工具和模糊语料，所有证据工具支持显式 `--project-root`、`--evidence-root`、`--baseline-archive`，默认查找也能从提交包结构定位项目。最终包约 2.7 MB，不包含 `.git`、虚拟环境、数据库和缓存。

无 Git 时，基准源码从 `analyze/baseline-src.tar.gz` 还原，不再依赖 `.git`。收尾修订后重新打包，把压缩包解压到独立临时目录，重新创建虚拟环境并安装，再依次运行：

- 业务测试：204 项通过，耗时 190 秒（全新环境受本机扫描影响）；
- 覆盖率：在 m04 模块上语句 99.34%、分支 96.43%，`coverage report --fail-under=90` 与 `check_coverage.py` 均通过；
- 原版异常重放：从归档还原基准源码，`overflow` 种子复现 `OverflowError`，退出码 77；
- 变异实验：五个案例全部 verified，`summary.json` 中 `baseline_kind` 为 `archive`，归档哈希与仓库内一致；
- 模糊变异验收：普通入口与结构化整数入口在基准均退出 0，在 INJ-01 变异体均退出 77 并保存样本，判定 verified。

植入实验和原版重放使用提交 `7f15722`，具体命令写入包内 `test/README.md`。上一轮验收日志保留在 `records/recheck-20261206/package-accept/`，504 文件验收包的日志在 `records/recheck-20261206/package-accept-r2/`；之后的五个证据工具修复通过本地回归和最终包复跑分别验证，未再重跑整包全新环境验收。该压缩包共 643 个文件，SHA-256 以交付清单为准。

```powershell
python -m pip install -e ".[dev,lab4]"
python -m pytest
python ../test/tools/lab4/run_mutations.py --project-root . `
  --evidence-root ../analyze --baseline-archive ../analyze/baseline-src.tar.gz
```

# 大模型使用与实验总结

本次继续由大模型辅助完成环境安装、测试脚本、候选缺陷分析、修复和结果整理。我提出实验范围、要求按阶段讲解，并要求保留过程记录，方便后续理解每种工具的用途和结果。

检查过程中也调整过大模型给出的判断。例如，早期材料直接将多处 `assert` 记为漏洞，后续核对时改为待验证；SQL 拼接警告则沿着输入来源继续追踪，结合测试判断实际影响。这些过程说明，候选问题需要进一步检查，报告中的判定要有对应依据。

本次比较明显的收获体现在测试范围上：已有 166 项测试通过，继续检查远期日期、非法数量和提前退房，仍然找到了遗漏。用例数量之外，还需要考虑哪些输入和操作组合没有被覆盖。修复时保留同一条失败测试，也便于确认改动是否真正解决了对应问题。

目前覆盖率集中于库存模块，模糊测试集中于数量入口，形式化验证集中于库存数值关系。后续可以沿订单操作序列继续扩展，并补充日期、金额、维修与改期组合的检查。个人操作记录和进一步的问题整理在 `用户体验与复盘.md` 中。

# 参考资料

- 实验要求：《实验四：软件分析、测试与修复》。
- 项目需求：`docs/requirements/requirements.md`。
- [Pylint 文档](https://pylint.readthedocs.io/en/latest/user_guide/usage/output.html)。
- [Bandit 文档](https://bandit.readthedocs.io/en/latest/)。
- [coverage.py 分支覆盖说明](https://coverage.readthedocs.io/en/latest/branch.html)。
- [Atheris 项目说明](https://github.com/google/atheris)。
- [ESBMC Python 使用说明](https://esbmc.github.io/docs/python/usage/)。
- [GitHub Actions Python 测试文档](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)。
