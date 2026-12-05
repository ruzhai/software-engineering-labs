"""运行审查：跨模块状态、库存归还、权限和异常输入回归。"""

from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from hotel.core.db import UnitOfWork
from hotel.core.errors import ConflictError, PermissionDenied, ValidationError
from hotel.core.money import yuan_to_cents
from hotel.m01_account.model import Role
from hotel.m02_store.model import RoomStatus
from hotel.m05_order.service import RoomRequest
from hotel.m07_room.model import WorkOrderType

START = date(2026, 11, 20)
END = date(2026, 11, 21)


def make_order(shop, order_service, payment_service, *, items=None, request="audit", paid=True):
    order = order_service.create_order(
        shop["customer"],
        store_id=shop["store"].id,
        request_no=request,
        items=items or [RoomRequest(shop["room_type"].id, 1)],
        check_in=START,
        check_out=END,
    )
    if paid:
        payment_service.pay(payment_service.create_payment(shop["customer"], order.id).pay_no)
    return order


@pytest.mark.parametrize("value", ["NaN", "sNaN", "Infinity", "-Infinity", "1e999", "1e100000"])
def test_invalid_money_is_business_error(value):
    with pytest.raises(ValidationError):
        yuan_to_cents(value)


def test_request_number_cannot_expose_other_customer_order(
    shop, account_service, order_service, payment_service
):
    make_order(shop, order_service, payment_service, paid=False)
    account_service.register_customer("李四", "13800000009", "secret1")
    other = account_service.login("13800000009", "secret1")
    with pytest.raises((PermissionDenied, ConflictError)):
        order_service.create_order(
            other,
            store_id=shop["store"].id,
            request_no="audit",
            items=[RoomRequest(shop["room_type"].id, 1)],
            check_in=START,
            check_out=END,
        )


def test_cancel_offline_order_restores_offline_not_online(
    shop, order_service, payment_service, inventory_service
):
    online = make_order(shop, order_service, payment_service, paid=False)
    inventory_service.set_offline_reserved(
        shop["manager"], room_type_id=shop["room_type"].id, on_date=START, reserved=2
    )
    offline = order_service.create_walk_in_order(
        shop["front"],
        store_id=shop["store"].id,
        customer_id=shop["customer"].user_id,
        request_no="offline",
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=START,
        check_out=END,
    )
    order_service.cancel_order(shop["front"], offline.id)
    inventory = inventory_service.query(shop["room_type"].id, START)
    assert inventory.online_sold == 1, online.id
    assert inventory.offline_sold == 0


def test_cancellation_releases_assigned_room(
    shop, order_service, payment_service, room_service, store_service
):
    order = make_order(shop, order_service, payment_service)
    room = store_service.list_rooms(shop["room_type"].id)[0]
    room_service.assign_room(shop["front"], order.id, room.id)
    order_service.cancel_order(shop["customer"], order.id)
    assert store_service.list_rooms(shop["room_type"].id)[0].status is RoomStatus.FREE
    assert room_service.assigned_rooms(order.id) == []


def test_modify_releases_old_room_assignment(
    shop, order_service, payment_service, room_service, store_service
):
    order = make_order(shop, order_service, payment_service)
    room = store_service.list_rooms(shop["room_type"].id)[0]
    room_service.assign_room(shop["front"], order.id, room.id)
    order_service.modify_order(
        shop["customer"],
        order.id,
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=date(2026, 11, 21),
        check_out=date(2026, 11, 22),
    )
    assert room_service.assigned_rooms(order.id) == []
    assert store_service.list_rooms(shop["room_type"].id)[0].status is RoomStatus.FREE


def test_cannot_assign_more_rooms_than_ordered(
    shop, order_service, payment_service, room_service, store_service
):
    order = make_order(shop, order_service, payment_service)
    rooms = store_service.list_rooms(shop["room_type"].id)
    room_service.assign_room(shop["front"], order.id, rooms[0].id)
    with pytest.raises(ConflictError):
        room_service.assign_room(shop["front"], order.id, rooms[1].id)


def test_mixed_room_types_can_be_assigned(
    shop, order_service, payment_service, room_service, store_service
):
    order = make_order(
        shop,
        order_service,
        payment_service,
        items=[RoomRequest(shop["room_type"].id, 1), RoomRequest(shop["twin"].id, 1)],
    )
    for room_type in (shop["room_type"], shop["twin"]):
        room_service.assign_room(
            shop["front"], order.id, store_service.list_rooms(room_type.id)[0].id
        )
    assert len(room_service.assigned_rooms(order.id)) == 2


def test_other_store_front_cannot_reject_work_order(shop, room_service, store_service):
    room = store_service.list_rooms(shop["room_type"].id)[0]
    work = room_service.submit_work_order(
        shop["manager"],
        room_id=room.id,
        work_type=WorkOrderType.REPAIR,
        reason="维修",
        involved_date=START,
    )
    other = replace(shop["front"], store_id="other-store")
    with pytest.raises(PermissionDenied):
        room_service.reject_work_order(other, work.id, "不能跨店")


def test_offline_quota_cannot_be_lowered_below_sold(shop, order_service, inventory_service):
    inventory_service.set_offline_reserved(
        shop["manager"], room_type_id=shop["room_type"].id, on_date=START, reserved=2
    )
    order_service.create_walk_in_order(
        shop["front"],
        store_id=shop["store"].id,
        customer_id=shop["customer"].user_id,
        request_no="offline",
        items=[RoomRequest(shop["room_type"].id, 2)],
        check_in=START,
        check_out=END,
    )
    with pytest.raises(ValidationError):
        inventory_service.set_offline_reserved(
            shop["manager"], room_type_id=shop["room_type"].id, on_date=START, reserved=1
        )


@pytest.mark.parametrize("operation", ["range", "work", "audit", "performance"])
def test_disabled_manager_cannot_use_remaining_endpoints(
    shop,
    database,
    pricing_service,
    room_service,
    store_service,
    audit_service,
    performance_service,
    operation,
):
    actor = shop["area_manager"] if operation == "range" else shop["manager"]
    with UnitOfWork(database) as conn:
        conn.execute("UPDATE user SET status = 'DISABLED' WHERE id = ?", (actor.user_id,))
    with pytest.raises(PermissionDenied):
        if operation == "range":
            pricing_service.set_price_range(
                actor,
                store_id=shop["store"].id,
                effective_date=START,
                min_cents=100,
                max_cents=90000,
            )
        elif operation == "work":
            room_service.submit_work_order(
                actor,
                room_id=store_service.list_rooms(shop["room_type"].id)[0].id,
                work_type=WorkOrderType.REPAIR,
                reason="维修",
                involved_date=START,
            )
        elif operation == "audit":
            audit_service.query_audit(actor)
        else:
            performance_service.snapshot_performance(
                actor,
                store_id=shop["store"].id,
                start=START,
                end=END,
            )


def test_store_manager_cannot_disable_self(shop, account_service):
    with pytest.raises(PermissionDenied):
        account_service.disable_user(shop["manager"], shop["manager"].user_id)


def test_area_manager_cannot_create_manager_in_other_area(shop, store_service, account_service):
    area = store_service.create_area("其他片区")
    store = store_service.create_store(area.id, "外店", "上海", "城区")
    with pytest.raises(PermissionDenied):
        account_service.create_staff(
            shop["area_manager"],
            name="外店店长",
            phone="13900000009",
            password="secret1",
            role=Role.STORE_MANAGER,
            store_id=store.id,
            area_id=shop["area"].id,
        )


def test_refunded_cancel_is_not_reconciliation_difference(
    shop, wired_order_service, payment_service
):
    order = make_order(shop, wired_order_service, payment_service)
    wired_order_service.cancel_order(shop["customer"], order.id)
    assert payment_service.reconcile(date(2026, 11, 14)) == []


def test_manager_cannot_request_deletion_of_another_store(
    shop, order_service, payment_service, audit_service, account_service, store_service
):
    order = make_order(shop, order_service, payment_service, paid=False)
    other_store = store_service.create_store(shop["area"].id, "其他店", "南京", "北区")
    account_service.bootstrap_staff(
        name="其他店长",
        phone="13900000009",
        password="secret1",
        role=Role.STORE_MANAGER,
        store_id=other_store.id,
    )
    manager = account_service.login("13900000009", "secret1")
    with pytest.raises(PermissionDenied):
        audit_service.request_deletion(
            manager, object_type="order", object_id=order.id, reason="跨店删除"
        )


def test_deleting_cancelled_order_with_modify_request_succeeds(
    shop, wired_order_service, payment_service, audit_service, clock
):
    order = wired_order_service.create_order(
        shop["customer"],
        store_id=shop["store"].id,
        request_no="delete-modify",
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=START,
        check_out=END + timedelta(days=1),
    )
    payment_service.pay(payment_service.create_payment(shop["customer"], order.id).pay_no)
    clock.set(datetime(2026, 11, 20, 19))
    wired_order_service.request_modify(
        shop["customer"],
        order.id,
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=START,
        check_out=END,
    )
    request = wired_order_service.request_cancel(shop["front"], order.id, "取消")
    wired_order_service.approve_cancel_request(shop["manager"], request.id)
    deletion = audit_service.request_deletion(
        shop["manager"], object_type="order", object_id=order.id, reason="删除"
    )
    audit_service.approve_deletion(shop["area_manager"], deletion.id)


def test_cancel_after_no_show_releases_room_and_offline_inventory(
    shop, order_service, inventory_service, payment_service, room_service, store_service, clock
):
    inventory_service.set_offline_reserved(
        shop["manager"], room_type_id=shop["room_type"].id, on_date=START, reserved=1
    )
    order = order_service.create_walk_in_order(
        shop["front"],
        store_id=shop["store"].id,
        customer_id=shop["customer"].user_id,
        request_no="offline-no-show",
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=START,
        check_out=END,
    )
    room = store_service.list_rooms(shop["room_type"].id)[0]
    room_service.assign_room(shop["front"], order.id, room.id)
    clock.set(datetime(2026, 11, 20, 22))
    assert payment_service.mark_no_show() == 1
    clock.set(datetime(2026, 11, 21, 12))
    assert payment_service.release_overdue_no_show() == 1
    assert payment_service.release_overdue_no_show() == 0
    assert inventory_service.query(shop["room_type"].id, START).offline_sold == 0
    assert room_service.assigned_rooms(order.id) == []


def test_new_room_updates_existing_inventory(shop, store_service, inventory_service):
    before = inventory_service.query(shop["room_type"].id, START).online_limit
    store_service.add_room(shop["room_type"].id, "新增房间")
    assert inventory_service.query(shop["room_type"].id, START).online_limit == before + 1


def test_missing_room_type_is_business_error(inventory_service):
    from hotel.core.errors import NotFound

    with pytest.raises(NotFound):
        inventory_service.query("missing", START)


@pytest.mark.parametrize("qty", [1.5, True, 10**100])
def test_invalid_room_quantities_do_not_reach_sql(shop, order_service, qty):
    with pytest.raises(ValidationError):
        order_service.create_order(
            shop["customer"],
            store_id=shop["store"].id,
            request_no="bad-qty",
            items=[RoomRequest(shop["room_type"].id, qty)],
            check_in=START,
            check_out=END,
        )


def test_past_due_payment_cannot_confirm_order_without_expiry_task(
    shop, order_service, payment_service, clock
):
    order = make_order(shop, order_service, payment_service, paid=False)
    payment = payment_service.create_payment(shop["customer"], order.id)
    clock.advance(minutes=16)
    payment_service.pay(payment.pay_no)
    from hotel.m05_order.model import OrderStatus

    assert order_service.get_order(shop["customer"], order.id).status is OrderStatus.CANCELLED


def test_repeated_modifications_refund_only_net_price_difference(
    shop, wired_order_service, payment_service, database
):
    order = make_order(shop, wired_order_service, payment_service)
    for room_type in (shop["twin"], shop["room_type"]):
        wired_order_service.modify_order(
            shop["customer"],
            order.id,
            items=[RoomRequest(room_type.id, 1)],
            check_in=START,
            check_out=END,
        )
    with UnitOfWork(database) as conn:
        refunded = conn.execute("SELECT COALESCE(SUM(amount_cents), 0) FROM refund").fetchone()[0]
    assert refunded == 0


def test_no_show_before_cutoff_can_assign_room_and_check_in(
    shop, order_service, payment_service, room_service, store_service, clock
):
    order = make_order(shop, order_service, payment_service)
    clock.set(datetime(2026, 11, 20, 22))
    payment_service.mark_no_show()
    room_service.assign_room(
        shop["front"], order.id, store_service.list_rooms(shop["room_type"].id)[0].id
    )
    from hotel.m05_order.model import OrderStatus

    assert room_service.check_in(shop["front"], order.id).status is OrderStatus.CHECKED_IN
