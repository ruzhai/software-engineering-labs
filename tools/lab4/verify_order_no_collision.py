"""强制订单号碰撞，核对重复落库、事务回滚与重试结果。

运行方式（仓库根目录，依赖 tests/conftest.py 的临时库夹具）：

    python -m pytest tools/lab4/verify_order_no_collision.py -p tests.conftest -s

设置 LAB4_COLLISION_OUT 时，结果 JSON 写入该路径；否则只打印。
"""

from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path

import pytest

from hotel.core.db import UnitOfWork
from hotel.core.errors import ConflictError
from hotel.m05_order.repository import OrderRepository
from hotel.m05_order.service import RoomRequest

DATES = (date(2026, 11, 20), date(2026, 11, 21), date(2026, 11, 22))


def test_forced_order_no_collision(shop, order_service, database, inventory_service):
    room_type_id = shop["room_type"].id
    kwargs = dict(
        store_id=shop["store"].id,
        items=[RoomRequest(room_type_id, 1)],
        check_in=DATES[0],
        check_out=DATES[-1] + timedelta(days=1),
    )
    first = order_service.create_order(shop["customer"], request_no="collision-1", **kwargs)
    before = [inventory_service.query(room_type_id, day).online_sold for day in DATES]

    fixed_no = first.order_no
    order_service._make_order_no = lambda now: fixed_no
    try:
        with pytest.raises(ConflictError) as error:
            order_service.create_order(shop["customer"], request_no="collision-2", **kwargs)
    finally:
        del order_service._make_order_no

    after_conflict = [inventory_service.query(room_type_id, day).online_sold for day in DATES]
    with UnitOfWork(database) as conn:
        persisted = OrderRepository(conn).find_order_by_request_no("collision-2")

    retry = order_service.create_order(shop["customer"], request_no="collision-2", **kwargs)
    after_retry = [inventory_service.query(room_type_id, day).online_sold for day in DATES]

    result = {
        "case": "forced order_no collision",
        "forced_order_no": fixed_no,
        "first_order_no": first.order_no,
        "exception": {
            "type": type(error.value).__name__,
            "message": str(error.value),
            "field": error.value.field,
        },
        "second_order_persisted": persisted is not None,
        "inventory_before": before,
        "inventory_after_conflict": after_conflict,
        "retry_order_no": retry.order_no,
        "retry_differs": retry.order_no != first.order_no,
        "inventory_after_retry": after_retry,
    }
    print("COLLISION_RESULT", json.dumps(result, ensure_ascii=False))

    out = os.environ.get("LAB4_COLLISION_OUT")
    if out:
        Path(out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    assert error.value.field == "request_no"
    assert persisted is None
    assert after_conflict == before
    assert retry.order_no != first.order_no
    assert after_retry == [count + 1 for count in before]
