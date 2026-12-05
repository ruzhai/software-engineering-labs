# 酒店预订管理系统（实验三实现）

按实验二的 UML 类图与 M1–M10 模块划分实现。Python 3.12 + SQLite + Tkinter。

## 安装与运行

在 `code` 目录下执行以下命令。需要 Python 3.12 或更高版本，且 Python 安装中包含
Tkinter（Windows 官方安装器通常包含）。首次安装开发工具需要能够连接 Python 包源。

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m hotel.seed      # 建库并写入演示数据
.venv/Scripts/python -m hotel.ui.app    # 启动界面
```

`hotel.seed` 会删除并重建当前工作目录下的 `data/hotel.db`，请只在初始化演示数据时运行，
不要在已有业务数据时重复执行。之后启动程序只需运行 `hotel.ui.app`。
两条命令应当在同一个 `code` 目录执行，否则会使用不同位置的数据库。

演示密码均为 `secret1`：顾客 `13800000001`、新街口前台 `13900000003`、
新街口店长 `13900000002`、片区负责人 `13900000001`。

支付与短信使用模拟通道。未付款订单超时后，支付回调会拒绝确认并记录对账差异；
批量超时释放、未到店标记和对账任务目前仍需手动调用，没有后台定时器。

## 测试与风格

```bash
.venv/Scripts/python -m pytest
.venv/Scripts/python -m black --check src tests
.venv/Scripts/python -m pylint src
```

新增的界面测试会创建并关闭真实 Tkinter 窗口，需要桌面图形环境。测试使用临时数据库，
不会重建 `code/data/hotel.db`。普通业务测试可用 `pytest --ignore=tests/test_ui_runtime.py` 单独运行。
界面场景定义在 `tests/_ui_scenarios.py`，由 `test_ui_runtime.py` 自动收集后逐个放入独立
Python 进程执行，隔离长期测试进程中的 Tcl/Tk 状态。每个场景只执行一次，失败或跳过都会使外层检查失败。

提交源码时保留 `pyproject.toml`、`src/` 和 `tests/` 结构，不要包含 `.venv/`、
`build/`、`*.egg-info/`、缓存或演示数据库。

## 目录

- `src/hotel/core/`：错误类型、时钟、金额、数据库访问
- `src/hotel/m01_account/` … `m10_notify/`：M1–M10 各模块，每个包含 model / repository / service
- `src/hotel/ui/`：Tkinter 界面
- `tests/`：service 层测试，背后接真实 SQLite
