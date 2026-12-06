"""M4 boundary matrix: pure model unit tests and real-SQLite component tests."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from hotel.core.db import UnitOfWork
from hotel.core.errors import NotFound, PermissionDenied, ValidationError
from hotel.m04_inventory.model import DailyInventory

DAY = date(2026, 11, 20)


@pytest.mark.parametrize(
    "limit,sold,reserved,offline", [(10, 0, 3, 0), (10, 10, 3, 3), (0, 0, 0, 0), (2, 4, 3, 1)]
)
def test_remaining_model(limit, sold, reserved, offline):
    row = DailyInventory("rt", DAY, limit, sold, reserved, offline)
    assert row.online_remaining == limit - sold
    assert row.offline_remaining == reserved - offline


def test_list_inclusive_and_missing_room_type(shop, inventory_service):
    rt = shop["room_type"].id
    rows = inventory_service.list_between(rt, DAY, DAY + timedelta(days=2))
    assert [r.inv_date for r in rows] == [DAY + timedelta(days=i) for i in range(3)]
    assert inventory_service.list_between(rt, DAY, DAY) == rows[:1]
    assert inventory_service.get_room_type_or_raise(rt) == shop["store"].id
    with pytest.raises(NotFound):
        inventory_service.get_room_type_or_raise("absent")
    with pytest.raises(NotFound):
        inventory_service.query("absent", DAY)


@pytest.mark.parametrize("reserved", [0, 10])
def test_reserved_formula_endpoints(shop, inventory_service, reserved):
    row = inventory_service.set_offline_reserved(
        shop["manager"], room_type_id=shop["room_type"].id, on_date=DAY, reserved=reserved
    )
    assert row.online_limit == 10 - reserved
    assert row.offline_remaining == reserved


@pytest.mark.parametrize("reserved", [-1, 11])
def test_invalid_reserved_preserves_inventory(shop, inventory_service, reserved):
    rt = shop["room_type"].id
    before = inventory_service.query(rt, DAY)
    with pytest.raises(ValidationError):
        inventory_service.set_offline_reserved(
            shop["manager"], room_type_id=rt, on_date=DAY, reserved=reserved
        )
    assert inventory_service.query(rt, DAY) == before


def test_reserved_scope_and_role(shop, inventory_service):
    for actor in (shop["customer"], replace(shop["manager"], store_id="other")):
        with pytest.raises(PermissionDenied):
            inventory_service.set_offline_reserved(
                actor, room_type_id=shop["room_type"].id, on_date=DAY, reserved=0
            )


def test_offline_exact_capacity_release_and_reuse(shop, database, inventory_service):
    rt = shop["room_type"].id
    inventory_service.set_offline_reserved(
        shop["manager"], room_type_id=rt, on_date=DAY, reserved=2
    )
    with UnitOfWork(database) as conn:
        assert inventory_service.reserve_offline(conn, rt, DAY, 2)
        assert not inventory_service.reserve_offline(conn, rt, DAY, 1)
        inventory_service.release_offline(conn, rt, DAY, 1)
        assert inventory_service.reserve_offline(conn, rt, DAY, 1)
    row = inventory_service.query(rt, DAY)
    assert row.offline_sold == 2 and row.online_sold == 0
    with pytest.raises(ValidationError):
        inventory_service.set_offline_reserved(
            shop["manager"], room_type_id=rt, on_date=DAY, reserved=1
        )


@pytest.mark.parametrize("channel", ["online", "offline"])
@pytest.mark.parametrize("qty", [-1, 0])
def test_reservation_nonpositive(shop, database, inventory_service, channel, qty):
    with pytest.raises(ValidationError):
        with UnitOfWork(database) as conn:
            getattr(inventory_service, "reserve_" + channel)(conn, shop["room_type"].id, DAY, qty)


def test_online_exact_limit_and_preserve_committed_sales(shop, database, inventory_service):
    rt = shop["room_type"].id
    inventory_service.query(rt, DAY)
    with UnitOfWork(database) as conn:
        assert inventory_service.reserve_online(conn, rt, DAY, 10)
        assert not inventory_service.reserve_online(conn, rt, DAY, 1)
    with pytest.raises(ValidationError):
        inventory_service.set_offline_reserved(
            shop["manager"], room_type_id=rt, on_date=DAY, reserved=1
        )


def test_recompute_reports_conflict_without_cancelling_sales(shop, database, inventory_service):
    rt = shop["room_type"].id
    inventory_service.query(rt, DAY)
    with UnitOfWork(database) as conn:
        assert not inventory_service.recompute(conn, rt, DAY)
        assert inventory_service.reserve_online(conn, rt, DAY, 10)
        conn.execute("UPDATE room SET status = 'REPAIRING' WHERE room_type_id = ?", (rt,))
        assert inventory_service.recompute(conn, rt, DAY)
    row = inventory_service.query(rt, DAY)
    assert row.online_limit == 0 and row.online_sold == 10


def test_release_rolls_back_with_outer_transaction(shop, database, inventory_service):
    rt = shop["room_type"].id
    inventory_service.query(rt, DAY)
    with UnitOfWork(database) as conn:
        inventory_service.reserve_online(conn, rt, DAY, 2)
    with pytest.raises(RuntimeError):
        with UnitOfWork(database) as conn:
            inventory_service.release_online(conn, rt, DAY, 1)
            raise RuntimeError("fault after release")
    assert inventory_service.query(rt, DAY).online_sold == 2
