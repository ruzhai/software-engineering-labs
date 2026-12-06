# 阶段 2：工具结果复核（2026-12-06）

此记录替代接手前的解释；旧版本完整保存在 analyze/intake-20261206/previous-interpretations/。自然版本基准 7f15722c7163fc6c275d9675a599d22b6674dbc6，当前 Pylint 4.1.5、Bandit 1.9.4。项目配置下 Pylint 为 0 条；Bandit 共 19 条，分布 {'B101': 14, 'B112': 1, 'B608': 3, 'B105': 1}。

纠正：每工具至多深入核验 5 条报告，合并计算 TP/FP；“关闭规则”不是误报证据；assert 警告不自动证明真实漏洞；无法复现不自动判 FP。旧材料的数量、版本与某些结论不一致，本轮不沿用。

选样：Pylint 1 TP/0 FP（植入未定义变量）；Bandit 2 TP/3 FP；大模型 5 TP/0 FP；ESBMC 1 TP/0 FP。订单号“碰撞后缺少重试”列为待验证，不计 TP/FP。误报比例为已核验样本内 FP/(TP+FP)：分别 0/1、3/5、0/5、0/1；不同选样与适用范围不能直接用于总体排名。

Bandit 的 SQL 植入版本有可复现漏洞，但同一 B608 报告在自然版本已经存在，因此不能声称工具精准识别了新插入行。Pylint 在四类业务/数据流植入上没有报告，在 INJ-05 报 E0602。大模型分析已看过候选与代码，不是盲测。

核验数据：analyze/*/true_positive.json 和 false_positive.json；完整原始输出 current/ 和 mutations/。学习检查点：请用户对照 BA-02 的固定 scope 与 INJ-02 的外部 action，解释两者为何不同；本人理解待用户确认。
