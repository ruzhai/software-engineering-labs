"""Bottom-up integration through all ten modules; only external channels simulated."""

from datetime import datetime, timedelta
import pytest

from hotel.core.db import UnitOfWork
from hotel.core.errors import ConflictError
from hotel.m02_store.model import RoomStatus
from hotel.m05_order.model import OrderStatus
from hotel.m05_order.service import RoomRequest
from hotel.m10_notify.model import NotificationStatus


@pytest.mark.parametrize("channel_fails", [False, True])
def test_ten_module_booking_lifecycle(
    shop,
    database,
    clock,
    account_service,
    store_service,
    pricing_service,
    inventory_service,
    wired,
    room_service,
    performance_service,
    audit_service,
    channel,
    channel_fails,
):
    customer = account_service.login("13800000001", "secret1")  # M1
    assert any(
        r.room_type_id == shop["room_type"].id for r in store_service.list_room_types("南京", 2)
    )  # M2
    start = clock.today()
    assert pricing_service.get_price(shop["room_type"].id, start).price_cents == 50000  # M3
    order = wired["order"].create_order(
        customer,
        store_id=shop["store"].id,
        request_no="integration-" + str(channel_fails),
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=start,
        check_out=start + timedelta(days=1),
    )  # M5
    assert inventory_service.query(shop["room_type"].id, start).online_sold == 1  # M4
    channel.fail = channel_fails
    pay = wired["payment"].create_payment(customer, order.id)
    wired["payment"].pay(pay.pay_no)  # M6
    assert wired["order"].get_order(customer, order.id).status is OrderStatus.CONFIRMED
    messages = wired["notify"].list_for_order(customer, order.id)  # M10
    assert messages[0].status is (
        NotificationStatus.FAILED if channel_fails else NotificationStatus.SENT
    )
    if channel_fails:
        assert messages[0].failure_reason
        channel.fail = False
        assert wired["notify"].retry_failed() == 1
    assert len(channel.sent) == 1
    room = store_service.list_rooms(shop["room_type"].id)[0]
    room_service.assign_room(shop["front"], order.id, room.id)
    room_service.check_in(shop["front"], order.id)  # M7
    clock.set(datetime(2026, 11, 15, 10))
    room_service.check_out(shop["front"], order.id)
    assert store_service.list_rooms(shop["room_type"].id)[0].status is RoomStatus.CLEANING
    room_service.change_room_status(shop["front"], room.id, RoomStatus.FREE)
    review = performance_service.submit_review(
        customer, order_id=order.id, score=5, content="verified"
    )  # M8
    assert review.order_id == order.id
    perf = performance_service.aggregate_performance(
        shop["manager"],
        store_id=shop["store"].id,
        start=start,
        end=start + timedelta(days=1),
        period="lab4",
    )
    assert perf.order_count == 1 and perf.avg_score == 5
    entries = audit_service.query_audit(shop["manager"])  # M9
    assert {e.action for e in entries} >= {
        "PAYMENT_CONFIRMED",
        "ORDER_CHECKED_IN",
        "ORDER_CHECKED_OUT",
    }
    with UnitOfWork(database) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_multi_night_failure_rolls_back_order_ledger_and_inventory(
    shop, database, clock, wired, inventory_service
):
    rt = shop["room_type"].id
    start = clock.today()
    for day in (start, start + timedelta(days=1)):
        inventory_service.query(rt, day)
    with UnitOfWork(database) as conn:
        inventory_service.reserve_online(conn, rt, start + timedelta(days=1), 10)
    with pytest.raises(ConflictError):
        wired["order"].create_order(
            shop["customer"],
            store_id=shop["store"].id,
            request_no="rollback-lab4",
            items=[RoomRequest(rt, 1)],
            check_in=start,
            check_out=start + timedelta(days=2),
        )
    assert inventory_service.query(rt, start).online_sold == 0
    with UnitOfWork(database) as conn:
        for table in ("orders", "order_item", "request_ledger", "payment", "notification"):
            assert conn.execute("SELECT COUNT(*) FROM " + table).fetchone()[0] == 0
