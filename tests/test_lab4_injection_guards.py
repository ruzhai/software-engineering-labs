"""Guards for independently replayed planted defects (never enabled in main source)."""

from datetime import date, timedelta
import pytest

from hotel.core.db import UnitOfWork
from hotel.core.errors import NotFound
from hotel.core.audit import record_audit
from hotel.m05_order.service import RoomRequest


def test_inventory_query_uses_requested_date(shop, inventory_service):
    day = date(2026, 11, 20)
    assert inventory_service.query(shop["room_type"].id, day).inv_date == day


def test_stock_boundary(shop, database, inventory_service):
    rt, day = shop["room_type"].id, date(2026, 11, 20)
    inventory_service.query(rt, day)
    with UnitOfWork(database) as conn:
        assert inventory_service.reserve_online(conn, rt, day, 10)
        assert not inventory_service.reserve_online(conn, rt, day, 1)


def test_audit_filter_is_data_not_sql(shop, database, audit_service, clock):
    with UnitOfWork(database) as conn:
        record_audit(
            conn,
            operator_id=shop["customer"].user_id,
            operator_role="CUSTOMER",
            action="SECRET",
            object_type="order",
            object_id="not-owned",
            moment=clock.now(),
            store_id=shop["store"].id,
        )
    result = audit_service.query_audit(shop["front"], action="x' OR 1=1 --")
    assert result == []


def test_missing_deletion_is_business_error(shop, audit_service):
    with pytest.raises(NotFound):
        audit_service.approve_deletion(shop["area_manager"], "missing")


def test_foreign_store_notification_is_denied(shop, store_service, account_service, wired, clock):
    from hotel.m01_account.model import Role
    from hotel.core.errors import PermissionDenied

    other = store_service.create_store(shop["area"].id, "Other", "南京", "other")
    account_service.bootstrap_staff(
        name="other",
        phone="13900000999",
        password="secret1",
        role=Role.FRONT_DESK,
        store_id=other.id,
    )
    stranger = account_service.login("13900000999", "secret1")
    order = wired["order"].create_order(
        shop["customer"],
        store_id=shop["store"].id,
        request_no="notify-guard",
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=clock.today(),
        check_out=clock.today() + timedelta(days=1),
    )
    pay = wired["payment"].create_payment(shop["customer"], order.id)
    wired["payment"].pay(pay.pay_no)
    with pytest.raises(PermissionDenied):
        wired["notify"].list_for_order(stranger, order.id)
