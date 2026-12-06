# LLM 原始输出（自然版本第一轮）

> 由当前编码助手按 `prompt.md` 审计生成，未做人工改写。后续人工核验见 `true_positive.json` / `false_positive.json` 与 `docs/process/lab4/records/stage2-自然版本分析.md`。

LLM-01 | src/hotel/m04_inventory/service.py:108 | 中 | release_online 未校验 qty 为正 | 调用方传入 qty <= 0 | 与 reserve_online 一样拒绝非正整数 | qty=-5 时仓储执行 MAX(online_sold - (-5), 0)，已售数量反而增加 5 | 否

LLM-02 | src/hotel/m04_inventory/service.py:122 | 中 | release_offline 未校验 qty 为正 | 调用方传入 qty <= 0 | 拒绝非正整数 | 线下已售数量反而增加，可能突破 offline_reserved | 否

LLM-03 | src/hotel/m09_audit/service.py:36 | 中 | query_audit 的 limit 未约束 | limit 为 0、负数或极大值 | 限定在合理区间（如 1..1000） | SQLite 对 LIMIT -1 返回全部行；极大值可造成大结果集与内存压力 | 否

LLM-04 | src/hotel/m04_inventory/service.py:49 | 低 | list_between 未校验 end >= start | end < start | 抛出 ValidationError，与 set_prices 等接口一致 | range 为空，直接返回空列表，调用方误以为“区间内没有库存记录” | 否

LLM-05 | src/hotel/m04_inventory/repository.py:59 | 低 | release_online 使用 MAX(...,0) 掩盖重复释放 | 同一订单/房型/日期被释放两次 | 暴露库存不变量冲突，便于排查 | 第二次释放静默把已售数量钳到 0，账面看似正常 | 是（可能是有意的防御式设计）

LLM-06 | src/hotel/m10_notify/service.py:88 | 低 | retry_failed 返回值只统计成功次数 | 存在失败但仍可重试的通知 | 返回值语义应在名称/文档中明确 | 返回 `retried`，失败尝试不计入，调用方可能误解为“重试了多少条” | 是（接口语义问题）

LLM-07 | src/hotel/m08_performance/service.py:118 | 低 | 绩效的订单数与入住率使用不同时间基准 | 统计区间跨月且订单创建日与入住日不同 | 两个指标使用同一时间口径 | order_count 按 orders.created_at 过滤，occupancy 按 stay_date 过滤 | 是（可能是有意的“下单量 + 入住量”口径）

LLM-08 | src/hotel/m10_notify/service.py:68 | 低 | 通知发送异常被吞掉后仍提交事务 | 通道不可用 | 订单不受影响，但应留下可观测记录 | 已写入 FAILED 通知并记录 failure_reason，符合 REQ-029 | 否（误报）

LLM-09 | src/hotel/m09_audit/service.py:143 | 低 | 保留期按自然年切分 | 当前日期为年中 | “超过 3 年”按滚动 3 年计算 | cutoff 固定为 year-3 的 1 月 1 日，年中统计会多算 | 是（策略口径需产品确认）

LLM-10 | src/hotel/m05_order/service.py:765 | 低 | 订单号依赖时间戳 + 随机后缀 | 同一秒内大量下单 | 订单号唯一 | 时间戳到秒，后缀来自 new_id，碰撞概率低但未显式重试 | 是（数据库唯一约束可兜底）
