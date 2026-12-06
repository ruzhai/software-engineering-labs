"""Lab4 natural defects: invalid releases, repair horizon and early checkout."""

from datetime import date, datetime, timedelta

import pytest

from hotel.core.db import UnitOfWork
from hotel.core.errors import ConflictError, ValidationError
from hotel.m02_store.model import RoomStatus
from hotel.m05_order.service import RoomRequest

DAY = date(2026, 11, 20)


@pytest.mark.parametrize("channel", ["online", "offline"])
@pytest.mark.parametrize("qty", [-1, 0, True, 1.5, 2**63])
def test_release_rejects_invalid_quantity_without_changing_inventory(
    shop, database, inventory_service, channel, qty
):
    rt = shop["room_type"].id
    inventory_service.set_offline_reserved(
        shop["manager"], room_type_id=rt, on_date=DAY, reserved=3
    )
    with UnitOfWork(database) as conn:
        getattr(inventory_service, "reserve_" + channel)(conn, rt, DAY, 2)
    before = inventory_service.query(rt, DAY)
    with pytest.raises(ValidationError):
        with UnitOfWork(database) as conn:
            getattr(inventory_service, "release_" + channel)(conn, rt, DAY, qty)
    assert inventory_service.query(rt, DAY) == before


@pytest.mark.parametrize("channel", ["online", "offline"])
@pytest.mark.parametrize("qty", [True, 1.5, 2**63])
def test_reserve_rejects_non_integer_or_overflow_quantity(
    shop, database, inventory_service, channel, qty
):
    rt = shop["room_type"].id
    inventory_service.query(rt, DAY)
    with pytest.raises(ValidationError):
        with UnitOfWork(database) as conn:
            getattr(inventory_service, "reserve_" + channel)(conn, rt, DAY, qty)
    assert inventory_service.query(rt, DAY).online_sold == 0


def test_repair_updates_existing_inventory_beyond_thirty_days(
    shop, clock, inventory_service, store_service, room_service
):
    rt = shop["room_type"].id
    distant = clock.today() + timedelta(days=60)
    room = store_service.list_rooms(rt)[0]
    assert inventory_service.query(rt, distant).online_limit == 10
    room_service.change_room_status(
        shop["front"], room.id, RoomStatus.REPAIRING, repair_until=distant + timedelta(days=5)
    )
    assert inventory_service.query(rt, distant).online_limit == 9
    room_service.change_room_status(shop["front"], room.id, RoomStatus.FREE)
    assert inventory_service.query(rt, distant).online_limit == 10


@pytest.mark.parametrize("channel", ["ONLINE", "OFFLINE"])
def test_early_checkout_releases_only_unused_nights_in_original_channel(
    shop, clock, wired, inventory_service, store_service, room_service, database, channel
):
    rt = shop["room_type"].id
    start, end = DAY, DAY + timedelta(days=3)
    kwargs = dict(
        store_id=shop["store"].id,
        request_no="early-" + channel,
        items=[RoomRequest(rt, 1)],
        check_in=start,
        check_out=end,
    )
    if channel == "OFFLINE":
        for i in range(3):
            inventory_service.set_offline_reserved(
                shop["manager"], room_type_id=rt, on_date=start + timedelta(days=i), reserved=2
            )
        order = wired["order"].create_walk_in_order(
            shop["front"], customer_id=shop["customer"].user_id, **kwargs
        )
    else:
        order = wired["order"].create_order(shop["customer"], **kwargs)
        pay = wired["payment"].create_payment(shop["customer"], order.id)
        wired["payment"].pay(pay.pay_no)
    clock.set(datetime(2026, 11, 20, 14))
    room_service.assign_room(shop["front"], order.id, store_service.list_rooms(rt)[0].id)
    room_service.check_in(shop["front"], order.id)
    clock.set(datetime(2026, 11, 21, 10))
    room_service.check_out(shop["front"], order.id)
    sold = "offline_sold" if channel == "OFFLINE" else "online_sold"
    other = "online_sold" if channel == "OFFLINE" else "offline_sold"
    assert getattr(inventory_service.query(rt, start), sold) == 1
    for day in (start + timedelta(days=1), start + timedelta(days=2)):
        row = inventory_service.query(rt, day)
        assert getattr(row, sold) == 0
        assert getattr(row, other) == 0
    with UnitOfWork(database) as conn:
        occupied = conn.execute(
            "SELECT stay_date FROM occupancy WHERE order_id = ?", (order.id,)
        ).fetchall()
        assert [row["stay_date"] for row in occupied] == [start.isoformat()]
    with pytest.raises(ConflictError):
        room_service.check_out(shop["front"], order.id)
    assert getattr(inventory_service.query(rt, start), sold) == 1


def test_reversed_inventory_range_is_rejected(shop, inventory_service):
    with pytest.raises(ValidationError):
        inventory_service.list_between(shop["room_type"].id, DAY + timedelta(days=1), DAY)
