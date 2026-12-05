# 检查脚本

实验三期间用来验证界面和业务规则的脚本，留在这里备查、也方便以后改动后重跑。

## 前提

在**仓库根目录**执行（脚本依赖当前目录下的 `data/hotel.db` 与 `src/`）。先装好环境并建库：

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
python -m pip install pillow      # 只有截图脚本需要
.venv/Scripts/python -m hotel.seed
```

## 脚本

| 脚本 | 作用 | 产物 |
|---|---|---|
| `ui_shots.py` | 按真实使用顺序走一遍四类角色，逐步截图 | `../界面截图/00–21` |
| `ui_shots_extra.py` | 补充异常与待办状态（注册、无结果、已取消、发送失败与重试、三类审批） | `../界面截图/22–30` |
| `ui_smoke.py` | 逐个构造全部界面并触发主要操作，检查是否报错 | 控制台 |
| `probe_boundaries.py` | 空库、精确时间点、输入边界、并发不超卖 | 控制台 |
| `probe_ui_actions.py` | 带数据点击审批、停用、打扫、开单等操作 | 控制台 |

```powershell
.venv/Scripts/python docs/process/lab3/_过程材料/_脚本/ui_shots.py
.venv/Scripts/python docs/process/lab3/_过程材料/_脚本/probe_boundaries.py
```

截图脚本会覆盖 `../界面截图/` 下的同名文件；两张探测脚本使用 `data/` 下的临时数据库，不会影响演示库。

## 说明

截图相关的脚本依赖桌面图形环境（会真实创建 Tkinter 窗口）。系统缩放不是 100% 时，截图按物理像素换算，脚本里已按 `实际屏幕尺寸 / Tk 逻辑尺寸` 的比例处理，无需改动。
