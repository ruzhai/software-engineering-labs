# 阶段 0：环境与基线记录

- 日期：2026-12-05（Asia/Shanghai）
- 状态：已形成基线证据；学习检查点「用户观察一条测试」待体验
- 对应计划：`实施计划.md` 第 4 节
- 结论先行：当前 HEAD `7f15722` 上完整测试 **166 passed / 0 failed / 0 error / 0 skipped**，耗时 142.70s；`black --check` 与 `pylint` 均通过。上述是本轮独立复跑结果，不是沿用实验三的历史记录。

## 1. 仓库与改动状态

| 项目 | 值 |
|---|---|
| 仓库根目录 | `D:/桌面放置/大三上/软件工程` |
| 分支 / HEAD | `main` / `7f15722c7163fc6c275d9675a599d22b6674dbc6` |
| 远程 | `origin` 与本地 `main` 一致（执行前核对） |
| 未提交改动 | `.gitignore` 已把忽略规则改为根目录 `/lab4/`；`docs/process/lab4/` 为新增未跟踪目录 |
| 业务代码改动 | 无 |
| 历史标签 | `lab1-final`、`lab2-final`、`lab3-final`，未移动 |

`.gitignore` 使用 `/lab4/` 后，仅根目录的要求原件目录被忽略；`docs/process/lab4/` 可纳入版本管理，`git check-ignore` 已确认其不再命中忽略规则。

## 2. 环境

| 项目 | 值 |
|---|---|
| 系统 | Windows 11（10.0.26300），主机名 `零号机` |
| Python | 3.12.10（MSC v.1943 64-bit） |
| 解释器 | 项目内 `.venv/Scripts/python.exe`；系统 `D:\Python312\python.exe` |
| Tk | 8.6 |
| SQLite | 3.49.1 |
| Git | 2.55.0.windows.2 |
| pytest | 9.2.0（pluggy 1.7.0） |
| Black | 26.10.1 |
| Pylint | 4.1.5（astroid 4.4.0） |
| 项目安装方式 | 本地 editable 安装，指向仓库根目录；`pytest` 的 `pythonpath = ["src"]` 亦优先使用工作区源码 |
| 运行时依赖 | 无第三方包，仅标准库 |
| Linux 环境 | WSL Ubuntu 已安装但处于 Stopped；Docker Desktop 已安装但守护进程未运行 |
| 数据库隔离 | 测试使用 pytest `tmp_path` 临时库，未触碰 `data/hotel.db` |

依赖完整清单见 `pip-freeze.txt`，环境原始输出见 `env-record.txt`。

## 3. 本轮运行

| 运行 ID | 命令 | 结果 | 证据 |
|---|---|---|---|
| RUN-0001 | `.venv/Scripts/python.exe -m pytest -ra --tb=short --junitxml=docs/process/lab4/records/stage0/pytest-baseline.xml` | 166 passed，142.70s，退出码 0 | `pytest-baseline.log`、`pytest-baseline.xml` |
| RUN-0002 | `.venv/Scripts/python.exe -m black --check src tests` | 82 files would be left unchanged，退出码 0 | `black-check.log` |
| RUN-0003 | `.venv/Scripts/python.exe -m pylint src` | 10.00/10，退出码 0 | `pylint-baseline.log` |
| RUN-0004 | `.venv/Scripts/python.exe -m pytest -vv tests/test_order.py::test_insufficient_inventory_rolls_back_the_whole_order` | 1 passed，0.79s，退出码 0 | `single-test-observation.log` |

JUnit 的 `timestamp` 为 `2026-12-05T23:04:54`，`tests="166"`、`failures="0"`、`errors="0"`、`skipped="0"`，可与历史 166 项区分。

## 4. 代表案例：多晚订单中途失败的整体回滚

测试文件：`tests/test_order.py:58`，用例 `test_insufficient_inventory_rolls_back_the_whole_order`。

测试做了什么：

1. 准备一家营业门店、10 间大床房，以及 11-20、11-21 两晚各 50,000 分的房价。
2. 先为 11-21 单独预留 10 间，使第二晚没有余量。
3. 以同一房型提交 11-20 入住、11-22 离店的两晚订单，预期抛出 `ConflictError`。
4. 断言第一晚 `online_sold == 0`：第一晚虽然先扣减过，但整单失败后必须回滚。
5. 断言第二晚 `online_sold == 10`：失败路径不得改动已有占用。

它验证的不是「函数返回了错误」，而是「失败后数据库状态没有留下半张订单」。业务实现在 `src/hotel/m05_order/service.py` 的 `create_order` 中通过 `UnitOfWork` 把扣库存与落单放在同一事务；`_reserve_all` 任一晚失败即抛错，事务回滚。

### 讲解与本人理解

- 智能体讲解：测试通过 = 在该用例给定的数据、调用顺序和断言范围内，代码行为符合预期；它不证明其他输入、并发交错或真实支付场景也正确。
- 用户实际观察：待体验（本轮尚未进行交互式观察）。
- 用户原话或经确认的理解：待填写，不能代写。
- 尚待体验：亲手选择一个断言，解释「如果去掉事务会发生什么」。

## 5. 事实、局限与异常

- 本机控制台对中文路径显示为乱码（Git Bash 编码问题），不影响命令执行与结果；原始日志中保留原样。
- 完整测试包含真实 Tk 场景，依赖桌面环境；CI 阶段需要把 Tk 用例放到有图形环境的 runner，或确认 Xvfb 方案。
- 本轮没有安装新依赖，没有修改业务代码，没有运行 `hotel.seed`，没有重建 `data/hotel.db`。
- 历史记录称 166 项通过；本轮同样是 166 项，但由新的 JUnit 时间戳与日志独立证明，未混用历史数据。

## 6. 下一步（阶段 1）

1. 新建 `.github/workflows/ci.yml`：Linux 跑业务测试，Windows 跑真实 Tk 场景；上传 JUnit 与日志。
2. 本地用 `act` 不可行时，先做 YAML 静态核对与命令逐条本地验证。
3. 远程推送属于对外操作，执行前需要用户单独确认。
4. 进入阶段 1 前，先完成本阶段的用户观察检查点或明确记为「待体验」。
