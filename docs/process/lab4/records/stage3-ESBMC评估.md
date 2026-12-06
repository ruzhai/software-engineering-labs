# 阶段 3：实际 ESBMC 适配与反例回放

已下载官方 v8.8 Windows 发行包，工具报告 ESBMC 8.8.0，Z3 4.13.3。原记录仅以“未安装”判不适用不充分，且已存在 Python 前端，旧结论归档。

Python 路线卡在 AST 转换并由证据 runner 超时结束；子进程额外清理时间导致实际耗时超过设定 60s，不能当作精确工具超时。Windows 的 --timeout 参数不受支持，失败输出保留；C 模型去掉该参数后用外部预算控制。

将真实 SQL 条件更新的数学关系转换为 C：$0 \le limit \le 100$、$0 \le sold \le limit$、$1 \le qty \le 100$；满足 $sold+qty \le limit$ 才增加 sold；断言 $0 \le sold \le limit$。模型无循环。正确条件验证成功；植入 $limit+1$ 条件验证失败，反例 limit=64、sold=19、qty=46，更新后65。通过实际原版/植入 SQLite InventoryRepository 重放，结果分别19/65，见 sqlite-counterexample.json。

结论仅涉及有界数值模型和这个实际反例，不覆盖 SQLite 事务、线程调度、Python 大整数或整个系统。日期、外部副作用不在模型中。Pylint+Bandit+LLM 作为课程允许的三分析路线已经落实；ESBMC 作为额外的、标明抽象范围的形式化实验。

命令与完整输出见 analyze/ESBMC/*.meta.json、*.stdout.txt、*.stderr.txt。本人理解待体验：为什么模型通过不能推出整个系统正确？
