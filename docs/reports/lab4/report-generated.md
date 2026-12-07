---
title: "实验四：软件分析、测试与修复"
subtitle: "酒店预订管理系统 · 过程证据版"
author: "曹继贤 · 241220031"
date: "2026 年 12 月 6 日"
lang: zh-CN
---

# 实验对象、目的与记录范围

本实验围绕 Python 3.12、Tkinter、SQLite 酒店预订系统，学习用工具发现代码问题、区分真实报告与误报，并通过单元、集成、模糊测试和 CI 建立修复证据。代码按 M1—M10 组织，支付和短信为模拟通道。

此文为智能体依据实际执行材料整理的报告来源，技术结果已核验，个人体验尚待本人补充；不把自动执行记录冒充本人感想。课程允许大模型辅助报告，最终表述和结论仍需本人检查。

自然版本基准：`7f15722c7163fc6c275d9675a599d22b6674dbc6`。本轮接手时工作区存在四处植入式改动，已完整保存 patch、源码与哈希到 analyze/intake-20261206/，然后恢复基准。自然测试与隔离植入测试分别进行，正常交付源码不含植入漏洞。修复源码首次远程验证提交为 dfb7d29；后续 CI 依赖和工具修订以运行 JSON 的 headSha 为准。

# 实验环境与证据方法

Windows Python3.12.10、pytest9.2.0、Pylint4.1.5、Black26.10.1、coverage7.18.0、Bandit1.9.4。WSL Ubuntu Python3.12.3、Atheris3.1.0。形式化工具为官方 Windows ESBMC8.8.0、Z3 4.13.3。精确安装日志和依赖清单随过程材料保存。

每次运行由 run_evidence.py 保存命令、工作目录、时间、退出码、stdout/stderr、HEAD 和全部生产 Python 文件 SHA-256。未提交源码的测试结果以这些哈希确定实际对象，不能只看 HEAD。业务使用临时 SQLite 库，时钟注入 FakeClock；用户原业务数据库未初始化或重建。

干净安装验证：用 `git archive HEAD` 导出源码，在全新 venv 中安装导出目录，并从 site-packages 导入 `hotel` 后注册登录。实际输出 27 张表、登录成功、结论通过，完整输出见 `docs/process/lab4/records/current/clean-install.log`。这确认提交源码不依赖工作区残留或 `data/hotel.db`。

本轮基线 166 项全部通过。随后新增自然缺陷探测，20 项实际失败；修复后相同20场景与植入 guards 通过。本地完整回归 211 项全部通过，另加一项 guard 后5项 guards 重新通过；CI 的实际最终数量见下面原始 JUnit。参数化实例数与 Python 测试函数数分开理解。

# 软件分析与工具比较

## 静态分析的配置与结果

Pylint 按项目配置扫描 src，结果0条；原配置关闭的设计/文档类规则完整保留。Bandit 同一基准扫描 19 条，规则分布为 `{'B101': 14, 'B112': 1, 'B608': 3, 'B105': 1}`。Bandit stdout 含进度行，保留原始字节，另提取 JSON 到 current/natural.json，未篡改报告。

选样遵守“每工具合计至多5条”，优先不同来源和后果。Pylint 核验1条植入 E0602：日期变量被改为 unknown_date，既有静态报告又有 NameError 失败测试，判 TP。自然版本0报告，无 FP 可供核验，JSON 为空，不虚构误报。

Bandit 核验2 TP、3 FP。INJ-02 含 action 拼接漏洞，guard 观察到注入值改变 SQL 文本并导致绑定数错误；但 B608 在原版同一 SQL 构造点也有，故工具只是标记了后来变得危险的查询，并未精准辨认新增漏洞行，也未证明成功越权。另检出本地演示密码，按环境限定 TP。原版固定角色 scope、固定删除表白名单和固定保留表白名单/列名三个 B608 报告，在说明的调用范围内判 FP。B101 只说明优化模式移除 assert，未证明正常调用能破坏不变量，留待核验；B112 的广泛吞异常也不直接定性。

接手前材料曾把“规则被关闭”当成误报，把多个 assert 直接当成漏洞，并按5条TP加5条FP选样。本轮纠正统计和理由，旧材料归档保存，不计入当前结论。

## 大模型分析与人工核验

由当前编码助手分析需求和相关代码，产品没有可核验精确修订标识，因此仅记可见产品身份与日期。提示目标、输入范围、原始旧输出和当前分析分别保存在 analyze/LLM/。上下文已经包含历史候选，不属于独立盲测，不计算大模型盲测检出率。

本轮自然问题经过失败测试确认，详见修复部分；旧候选“订单号碰撞后缺少重试”列为待验证：数据库 UNIQUE 只能否定“重复落库”这一拆分主张，碰撞频率与失败后果本次未测。其余口径争议保留待核验。

## 形式化工具的使用与边界

ESBMC Python 路线在 AST 转换阶段没有完成，原始超时证据保留。Windows 不支持内部 --timeout，去掉后对 C 模型用外部预算控制。依据真实库存条件更新，将数值关系转换为 C，约束 $0 \le limit \le 100$、$0 \le sold \le limit$、$1 \le qty \le 100$，断言扣减后 $0 \le sold \le limit$。

正确条件模型验证成功；把守卫改为 sold+qty<=limit+1 后失败。反例 limit=64、sold=19、qty=46，更新后65。将相同输入喂给真正的 SQLite 仓储代码：原版拒绝并保持19，植入版接受变成65。反例因此与项目逻辑建立联系。

这只验证有界数学模型，没有验证 SQLite 并发、事务隔离、Python全部整数语义或整个应用。课程允许的两静态工具加大模型路线已落实；形式化是额外的明确范围实验。

## 主动植入实验

每次重建固定基准的独立临时副本，只替换一处植入文件；保存源码、patch、哈希和命令。四处为接手已有变体，第五处为本轮新增未定义变量。guards在正常版本5项通过，在各变体分别失败，证明测试能够识别这些后果。

| 编号 | 实际路径 | 动态结果 |
|---|---|---|
| INJ-05 | src/hotel/m04_inventory/service.py | guard 失败（exit 1） |
| INJ-01 | src/hotel/m04_inventory/repository.py | guard 失败（exit 1） |
| INJ-02 | src/hotel/m09_audit/repository.py | guard 失败（exit 1） |
| INJ-03 | src/hotel/m09_audit/service.py | guard 失败（exit 1） |
| INJ-04 | src/hotel/m10_notify/service.py | guard 失败（exit 1） |

INJ-01：库存条件多允许一间；INJ-02：外部 action 拼入 SQL；INJ-03：删除申请缺失检查被移除；INJ-04：跨店通知范围检查被移除；INJ-05：日期变量未定义。Pylint 仅检出 INJ-05；Bandit 对 INJ-02有警告但与原版相同，不能用“新增告警”识别；其余模式未检出。ESBMC 只对适配的 INJ-01 模型给结论，其余 N/A。大模型已见答案，仅作辅助解释。

## 误报评估与推荐组合

| 工具 | 核验TP | 核验FP | 样本内误报比例 | 解释 |
|---|---|---|---|---|
| Pylint | 1 | 0 | 0/1 | 擅长未定义变量等静态错误，业务边界可漏检 |
| Bandit | 2 | 3 | 3/5 | 规则给出安全线索，需追踪输入与调用约束；一条演示密码按环境限定 TP |
| 大模型 | 5 | 0 | 0/5 | 能联系业务规则，结论必须由复现核验；另 1 条重试候选待验证 |
| ESBMC | 1 | 0 | 0/1 | 约束范围内反例明确，适配成本和范围需交代 |

比例采用 FP/(TP+FP)，是所选报告的误报占比，不是有完整负例总体的严格假阳性率。样本、来源和能力范围不同，不据此排工具总排名。推荐规则扫描定位线索、语义审计提出候选、真实数据库测试确认后果，再对小范围关键性质做形式化补充。

# 单元测试与覆盖率

选取 M4 库存子功能，包含 model、service、repository。DailyInventory 属性计算为纯单元测试；service连接真实 SQLite 的用例标为组件测试，订单/房态跨模块用例标为集成。覆盖率统计覆盖同一 M4 包，不能把数据库组件用例冒称完全隔离单元测试。

目标专项 52 项全部通过。语句覆盖 145/149，即 97.32%；分支 23/26，即 88.46%。超过课程一个子功能80%覆盖或10条用例的要求，也达到内部90%语句、85%分支目标。HTML、JSON、XML与原始数据均保留，无新增排除规则。

主要矩阵：模型剩余量四组合；区间首尾和缺失房型；保留额度0/等于房数/超限/负数；保留低于线下已售；线上上限低于线上已售；线上与线下恰好售满和超量；非正数、布尔、小数和极大整数；释放与回滚；维修引起已售超上限的冲突；维修远期联动；提前退房原渠道归还。用例的预期来自需求和不变量，未把错误现状写成预期。

覆盖命令见 coverage-run.meta.json。coverage.py 默认表格的总百分比会合并语句与分支机会，本文将二者分开计算；CI 使用 check_coverage.py 分别设阈值。

# 集成测试

方法为沿业务主线自底向上集成，真实服务/仓储/数据库接通，外部支付短信使用项目的模拟通道。

两条生命周期分别令通知正常与失败：M1登录、M2查房源、M3取价、M5下单与M4扣库存、M6确认支付、M10通知/重试、M7排房入住退房打扫、M8评价绩效、M9查询审计。每个模块都有行为断言，不靠创建对象凑模块。正常与失败两条均通过，失败通知恢复后只发一条。

第三条多晚中途无库存：预期第二晚拒绝、第一晚回滚，同时 orders/order_item/request_ledger/payment/notification 均无残留。实际一致；SQLite外键与完整性检查通过。更多并发回归沿用现有支付取消竞争、抢最后一间房和抢同一实体房间测试。

# 模糊测试

Atheris3.1.0 在 WSL Python3.12 运行，目标为真实 InventoryService.reserve_online 和SQLite。输入字节按ASCII整数文本解析，非法文本返回；预期 ValidationError 视为正常拒绝，其他异常保留。每次用事务回滚隔离输入状态。参数包含 seed=20261206、max_len=64，初始语料含1、0、-1与人工准备的2^63边界。

原版加载边界种子即触发 OverflowError，exit77，生成 crash-d19055ecd1c9cab3f516f9888c7ca206d006231c。它是Python未捕获异常，不是声称原生段错误；该值属于人为边界种子，不是随机探索首次发现。

独立重建原版后固定重放同一样本仍 exit77；修复版重放 exit0并转成受控业务拒绝。固定重放不称为持续模糊运行。修复后的实际600秒预算长跑结果：**Done 207543836 runs in 601 second(s)**，退出码 0；CI还有一次60秒冒烟。为确认输入确实到达业务入口，另用整数文本生成器运行 Done 1704335 runs in 21 second(s)，最后一次计数为 calls=1700000、parsed_integer=1364651、sqlite_attempts=451541、business_rejections=913110。此前 180 秒规模运行 Done 14346108 runs in 181 second(s)（exit 0），其 libFuzzer 直接退出未打印业务计数，只作为规模参考。原始次数、覆盖反馈与语料见日志，不以运行无崩溃证明任意输入安全。

# 缺陷定位与修复

## DEF-01：库存数量校验不完整

依据：REQ-027/REQ-013。原位置 `src/hotel/m04_inventory/service.py:108`（行号绑定自然版本）。症状：负数释放反增已售；浮点/布尔值被接受；大整数触发原始 SQLite OverflowError。

根因线索：`release_online/release_offline 缺少正整数校验；reserve 只检查 <= 0`。修复：四个扣减/释放入口共用严格正整数与范围校验，且在数据库绑定前执行。

先运行 test_lab4_regressions.py，原版场景失败，保存 natural-red.xml/stdout/meta；相同测试修复后通过，保存 natural-green；完整测试与远程CI随后通过。数量问题的多种参数为同一入口契约根因，不将每个参数冒称独立缺陷。

## DEF-02：维修重算遗漏远期库存

依据：REQ-034。原位置 `src/hotel/m07_room/service.py:358`（行号绑定自然版本）。症状：先建立第 60 天库存，再登记持续至第 65 天的维修，第 60 天上限仍为 10 而应为 9。

根因线索：`start + timedelta(days=REPAIR_HORIZON_DAYS)`。修复：除短期窗口外，更新所有已存在的远期库存日期；修复回空闲也重算，避免稀疏日期造成巨大区间遍历。

先运行 test_lab4_regressions.py，原版场景失败，保存 natural-red.xml/stdout/meta；相同测试修复后通过，保存 natural-green；完整测试与远程CI随后通过。数量问题的多种参数为同一入口契约根因，不将每个参数冒称独立缺陷。

## DEF-03：提前退房未释放未用房晚

依据：REQ-013。原位置 `src/hotel/m07_room/service.py:151`（行号绑定自然版本）。症状：20 日入住、23 日离店，21 日退房后 21/22 日线上或线下已售仍为 1，占房记录仍覆盖未用房晚。

根因线索：`check_out 只变更房态与订单状态`。修复：同一事务按原销售渠道归还未用晚次，删除未来 occupancy，保留已用首晚和历史订单金额。

先运行 test_lab4_regressions.py，原版场景失败，保存 natural-red.xml/stdout/meta；相同测试修复后通过，保存 natural-green；完整测试与远程CI随后通过。数量问题的多种参数为同一入口契约根因，不将每个参数冒称独立缺陷。

## DEF-04：倒置库存日期区间静默返回空

依据：REQ-027/服务入口一致性。原位置 `src/hotel/m04_inventory/service.py:49`（行号绑定自然版本）。症状：结束日早于开始日时静默空结果，无法区别无数据与输入错误；此项为接口健壮性修复。

根因线索：`range((end - start).days + 1)`。修复：入口先校验 end >= start，错误不创建库存行。

先运行 test_lab4_regressions.py，原版场景失败，保存 natural-red.xml/stdout/meta；相同测试修复后通过，保存 natural-green；完整测试与远程CI随后通过。数量问题的多种参数为同一入口契约根因，不将每个参数冒称独立缺陷。

## DEF-05：线下保留额度未校验整数类型

依据：REQ-033。原位置 `src/hotel/m04_inventory/service.py:63`（行号绑定自然版本）。症状：bool 被当作 1、float 可写入并产生 8.5 上限、字符串直接 TypeError；临时库已复现。

根因线索：`set_offline_reserved 只判断 reserved < 0`。修复：与数量入口一致：非负整数、排除 bool、上限 2^31-1，错误字段 reserved。

先运行 test_lab4_regressions.py，原版场景失败，保存 natural-red.xml/stdout/meta；相同测试修复后通过，保存 natural-green；完整测试与远程CI随后通过。数量问题的多种参数为同一入口契约根因，不将每个参数冒称独立缺陷。

提前退房使用实际退房日及至少保留已用首晚的规则，归还后续房晚；未新增提前退房自动退款，历史明细与金额保持用于审计。这个范围在说明中明确，后续若业务要求按小时或首晚退款，需要另定义规则。

# 持续集成

最新已保存运行：[47594144245](https://github.com/ruzhai/software-engineering-labs/actions/runs/47594144245)，事件 push，提交 `6663a3864c15b5e084f10ed7bfcefaef08689155`，结论 success。

| 任务 | 结果 |
|---|---|
| Tk UI tests (Windows) | success |
| Atheris smoke (Linux) | success |
| Business tests (Linux) | success |

首轮远程运行（47593798042）成功但出现旧 Actions 的 Node20 弃用提示；随后依据官方实际 release 更新 checkout、setup-python、upload-artifact 为 v7 系列精确版本，第二轮（47594144245）三任务再次成功。本节表格、JUnit 与结果摘要以第二轮为准；两轮 JSON、日志与产物均保存在 current/。截图来自首轮，第二轮未重复截图，以 ci-latest.json、ci-latest.log 和 ci-latest-artifacts/ 为准。用户尚未亲自观察，截图由智能体实际操作浏览器取得。

远程JUnit（第二轮）：

- `docs/process/lab4/records/current/ci-latest-artifacts/junit-business/junit-business.xml`：194 项，失败 0，错误 0。
- `docs/process/lab4/records/current/ci-latest-artifacts/junit-ui/junit-ui.xml`：18 项，失败 0，错误 0。

![首轮实际运行总览](../../process/lab4/records/current/screenshots/ci-summary.png)

![首轮实际成功步骤](../../process/lab4/records/current/screenshots/ci-business-steps.png)

完整工作流如下，触发条件、业务与Tk分工、覆盖率阈值及上传步骤在配置内注释说明。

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
