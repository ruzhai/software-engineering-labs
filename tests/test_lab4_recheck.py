"""Recheck regressions found in the design review: reserved type and work-order linkage."""

from datetime import date, datetime, timedelta

import pytest

from hotel.core.errors import ValidationError
from hotel.m02_store.model import RoomStatus
from hotel.m05_order.service import RoomRequest
from hotel.m07_room.model import WorkOrderType

DAY = date(2026, 11, 20)


def _checked_in_order(shop, clock, wired, store_service, room_service, start, request_no):
    end = start + timedelta(days=3)
    order = wired["order"].create_order(
        shop["customer"],
        store_id=shop["store"].id,
        request_no=request_no,
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=start,
        check_out=end,
    )
    payment = wired["payment"].create_payment(shop["customer"], order.id)
    wired["payment"].pay(payment.pay_no)
    clock.set(datetime.combine(start, datetime.min.time()).replace(hour=14))
    room_service.assign_room(
        shop["front"], order.id, store_service.list_rooms(shop["room_type"].id)[0].id
    )
    room_service.check_in(shop["front"], order.id)
    return order, end


@pytest.mark.parametrize("reserved", [True, 1.5, "1", 2**31])
def test_offline_reserved_rejects_non_integer_without_changing_inventory(
    shop, inventory_service, reserved
):
    rt = shop["room_type"].id
    before = inventory_service.query(rt, DAY)
    with pytest.raises(ValidationError) as error:
        inventory_service.set_offline_reserved(
            shop["manager"], room_type_id=rt, on_date=DAY, reserved=reserved
        )
    assert error.value.field == "reserved"
    assert inventory_service.query(rt, DAY) == before


def test_offline_reserved_zero_is_legal(shop, inventory_service):
    row = inventory_service.set_offline_reserved(
        shop["manager"], room_type_id=shop["room_type"].id, on_date=DAY, reserved=0
    )
    assert row.offline_reserved == 0


def test_work_order_recomputes_inventory_from_actual_start(
    shop, clock, inventory_service, store_service, room_service
):
    rt = shop["room_type"].id
    today = clock.today()
    room = store_service.list_rooms(rt)[0]
    assert inventory_service.query(rt, today).online_limit == 10
    assert inventory_service.query(rt, today + timedelta(days=3)).online_limit == 10

    work_order = room_service.submit_work_order(
        shop["manager"],
        room_id=room.id,
        work_type=WorkOrderType.REPAIR,
        reason="空调故障",
        involved_date=today + timedelta(days=3),
    )
    room_service.execute_work_order(
        shop["front"], work_order.id, repair_until=today + timedelta(days=5)
    )

    assert inventory_service.query(rt, today).online_limit == 9
    assert inventory_service.query(rt, today + timedelta(days=3)).online_limit == 9
    assert store_service.list_rooms(rt)[0].status is RoomStatus.REPAIRING


@pytest.mark.parametrize("checkout_offset", [0, 3, 4])
def test_checkout_releases_only_nights_after_checkout(
    shop, clock, wired, inventory_service, store_service, room_service, checkout_offset
):
    rt = shop["room_type"].id
    start = clock.today()
    order, _ = _checked_in_order(
        shop, clock, wired, store_service, room_service, start, f"checkout-{checkout_offset}"
    )
    checkout_day = start + timedelta(days=checkout_offset)
    clock.set(datetime.combine(checkout_day, datetime.min.time()).replace(hour=10))
    room_service.check_out(shop["front"], order.id)

    assert inventory_service.query(rt, start).online_sold == 1
    for offset in range(1, 3):
        expected = (
            0
            if start + timedelta(days=offset) >= max(checkout_day, start + timedelta(days=1))
            else 1
        )
        assert inventory_service.query(rt, start + timedelta(days=offset)).online_sold == expected


def test_checkout_rollback_restores_released_nights(
    shop, clock, wired, inventory_service, store_service, room_service, monkeypatch
):
    rt = shop["room_type"].id
    start = clock.today()
    order, _ = _checked_in_order(
        shop, clock, wired, store_service, room_service, start, "checkout-rollback"
    )
    clock.set(datetime.combine(start + timedelta(days=1), datetime.min.time()).replace(hour=10))

    def boom(*args, **kwargs):
        raise RuntimeError("audit down")

    monkeypatch.setattr("hotel.m07_room.service.record_audit", boom)
    with pytest.raises(RuntimeError):
        room_service.check_out(shop["front"], order.id)

    for offset in range(3):
        assert inventory_service.query(rt, start + timedelta(days=offset)).online_sold == 1
