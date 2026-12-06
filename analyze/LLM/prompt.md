# LLM 提示词（自然版本第一轮）

## 角色

你是 Python 后端代码审计员，熟悉 SQLite、Tkinter、事务边界、库存扣减与权限模型。只根据给出的代码与需求片段判断，不臆造未提供的实现。

## 任务

在酒店预订系统自然版本中寻找“可复现的功能/可靠性/安全问题”，按严重度排序。重点检查：

1. 公共 service 方法是否缺少参数边界校验；
2. 数据库访问是否把用户输入拼进 SQL；
3. 事务、锁、库存扣减是否存在超卖、漏释放或重复释放；
4. 异常路径是否吞掉错误或返回与接口契约不一致的值；
5. 权限与数据范围是否有绕过。

## 约束

- 每条结论必须给出 `文件:行号`、触发条件、预期行为、实际行为；
- 没有证据的猜测标为“待验证”，不要当成真阳性；
- 不要报告纯风格问题（Pylint 已覆盖）；
- 最多输出 10 条，宁缺毋滥。

## 输入代码

### A. 库存服务（src/hotel/m04_inventory/service.py，节选）

```python
def available_rooms(self, conn, room_type_id, on_date):
    store_repo = StoreRepository(conn)
    return store_repo.count_rooms(room_type_id) - store_repo.count_under_repair(room_type_id, on_date)

def list_between(self, room_type_id, start, end):
    with UnitOfWork(self._db) as conn:
        repo = InventoryRepository(conn)
        for offset in range((end - start).days + 1):
            self.ensure_row(conn, room_type_id, date.fromordinal(start.toordinal() + offset))
        return repo.list_between(room_type_id, start, end)

def reserve_online(self, conn, room_type_id, on_date, qty):
    if qty <= 0:
        raise ValidationError("间数必须为正整数", field="qty")
    self.ensure_row(conn, room_type_id, on_date)
    return InventoryRepository(conn).try_reserve_online(room_type_id, on_date, qty)

def release_online(self, conn, room_type_id, on_date, qty):
    self.ensure_row(conn, room_type_id, on_date)
    InventoryRepository(conn).release_online(room_type_id, on_date, qty)

def release_offline(self, conn, room_type_id, on_date, qty):
    self.ensure_row(conn, room_type_id, on_date)
    InventoryRepository(conn).release_offline(room_type_id, on_date, qty)

def release_order(self, conn, order):
    release = self.release_offline if order.sales_channel == "OFFLINE" else self.release_online
    for item in order.items:
        release(conn, item.room_type_id, item.stay_date, item.qty)
```

### B. 库存仓储（src/hotel/m04_inventory/repository.py，节选）

```python
def release_online(self, room_type_id, on_date, qty):
    self.conn.execute(
        "UPDATE daily_inventory SET online_sold = MAX(online_sold - ?, 0)"
        " WHERE room_type_id = ? AND inv_date = ?",
        (qty, room_type_id, on_date.isoformat()),
    )
```

### C. 审计服务（src/hotel/m09_audit/service.py，节选）

```python
def query_audit(self, actor, *, action=None, limit=100):
    scope, params = self._scope_of(actor)
    with UnitOfWork(self._db) as conn:
        ensure_active(conn, actor)
        return AuditRepository(conn).list_entries(scope, params, action, limit)
```

### D. 审计仓储（src/hotel/m09_audit/repository.py，节选）

```python
def list_entries(self, scope_sql, params, action, limit):
    sql = f"SELECT * FROM audit_log WHERE {scope_sql}"
    query_params = list(params)
    if action:
        sql += " AND action = ?"
        query_params.append(action)
    sql += " ORDER BY created_at DESC LIMIT ?"
    query_params.append(limit)
    rows = self.conn.execute(sql, tuple(query_params)).fetchall()
    ...
```

### E. 通知服务（src/hotel/m10_notify/service.py，节选）

```python
def _on_event(self, event):
    if event.type not in TEMPLATES:
        return
    with UnitOfWork(self._db) as conn:
        repo = NotificationRepository(conn)
        if repo.of_order_and_type(event.order_id, event.type) is not None:
            return
        text = self._render(event)
        payload = json.dumps({"phone": event.phone, "text": text}, ensure_ascii=False)
        try:
            self._channel.send(event.phone, text)
            status, reason, sent_at = NotificationStatus.SENT, None, self._clock.now()
        except Exception as exc:
            status, reason, sent_at = NotificationStatus.FAILED, str(exc), None
        repo.insert(Notification(..., status=status, retry_count=0, ...))

def retry_failed(self):
    with UnitOfWork(self._db) as conn:
        repo = NotificationRepository(conn)
        pending = repo.list_failed(MAX_RETRIES)
        retried = 0
        for notification in pending:
            data = json.loads(notification.payload)
            try:
                self._channel.send(data["phone"], data["text"])
            except Exception as exc:
                retries = notification.retry_count + 1
                status = (NotificationStatus.GIVE_UP if retries >= MAX_RETRIES
                          else NotificationStatus.FAILED)
                repo.update_result(notification.id, status, str(exc), retries, None)
            else:
                repo.update_result(notification.id, NotificationStatus.SENT, None,
                                   notification.retry_count + 1, self._clock.now())
                retried += 1
    return retried
```

## 输出格式

按 `LLM-编号 | 文件:行号 | 严重度 | 结论 | 触发条件 | 预期 | 实际 | 待验证?` 每行一条。
