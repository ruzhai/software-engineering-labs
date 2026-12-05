"""第二轮复核：真实账号权限、请求重放、事务竞态和输入边界。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from threading import Barrier

import pytest

from hotel.core.db import UnitOfWork
from hotel.core.errors import ConflictError, PermissionDenied, ValidationError
from hotel.m01_account.model import Role
from hotel.m05_order.model import OrderStatus
from hotel.m05_order.service import RoomRequest

START = date(2026, 11, 20)
END = date(2026, 11, 21)


def place(shop, service, request="security", qty=1):
    return service.create_order(
        shop["customer"],
        store_id=shop["store"].id,
        request_no=request,
        items=[RoomRequest(shop["room_type"].id, qty)],
        check_in=START,
        check_out=END,
    )


@pytest.mark.parametrize("role", [Role.FRONT_DESK, Role.STORE_MANAGER])
def test_other_store_cannot_read_order_notifications(
    shop, wired, store_service, account_service, role
):
    order = place(shop, wired["order"])
    payment = wired["payment"].create_payment(shop["customer"], order.id)
    wired["payment"].pay(payment.pay_no)
    store = store_service.create_store(shop["area"].id, "其他店", "南京", "北区")
    account_service.bootstrap_staff(
        name="其他员工",
        phone="13900000009",
        password="secret1",
        role=role,
        store_id=store.id,
    )
    actor = account_service.login("13900000009", "secret1")
    with pytest.raises(PermissionDenied):
        wired["notify"].list_for_order(actor, order.id)


def test_transferred_staff_old_session_cannot_operate_previous_store(
    shop, database, store_service, order_service, payment_service, room_service
):
    order = place(shop, order_service)
    payment_service.pay(payment_service.create_payment(shop["customer"], order.id).pay_no)
    store = store_service.create_store(shop["area"].id, "调入店", "南京", "北区")
    with UnitOfWork(database) as conn:
        conn.execute("UPDATE user SET store_id = ? WHERE id = ?", (store.id, shop["front"].user_id))
    with pytest.raises(PermissionDenied):
        room_service.assign_room(
            shop["front"], order.id, store_service.list_rooms(shop["room_type"].id)[0].id
        )


def test_session_cannot_elevate_own_role(shop, account_service):
    fake = replace(shop["customer"], role=Role.STORE_MANAGER, store_id=shop["store"].id)
    with pytest.raises(PermissionDenied):
        account_service.disable_user(fake, shop["front"].user_id)


def test_one_wrong_attempt_after_lock_expiry_does_not_relock(account_service, clock):
    account_service.register_customer("锁定测试", "13800000008", "secret1")
    for _ in range(5):
        with pytest.raises(ValidationError):
            account_service.login("13800000008", "wrong")
    clock.advance(minutes=16)
    with pytest.raises(ValidationError):
        account_service.login("13800000008", "wrong")
    assert account_service.login("13800000008", "secret1").name == "锁定测试"


def test_same_request_number_with_changed_payload_is_rejected(shop, order_service):
    original = place(shop, order_service)
    with pytest.raises(ConflictError):
        place(shop, order_service, qty=2)
    assert order_service.get_order(shop["customer"], original.id).items[0].qty == 1


def test_order_amount_overflow_is_business_error(shop, pricing_service, order_service):
    pricing_service.set_price_range(
        shop["area_manager"],
        store_id=shop["store"].id,
        effective_date=START,
        min_cents=0,
        max_cents=2**63 - 1,
    )
    pricing_service.set_price(
        shop["manager"],
        room_type_id=shop["room_type"].id,
        on_date=START,
        price_cents=2**62,
    )
    with pytest.raises(ValidationError):
        place(shop, order_service, qty=2)


def test_query_treats_sql_text_as_data(shop, store_service):
    assert store_service.list_room_types("南京' OR 1=1 --", 2) == []


def test_same_request_race_has_one_order_and_one_inventory_deduction(
    shop, order_service, inventory_service, database
):
    database.lock_timeout = 30
    barrier = Barrier(12)

    def worker(_):
        barrier.wait(timeout=10)
        return place(shop, order_service).id

    with ThreadPoolExecutor(max_workers=12) as pool:
        ids = list(pool.map(worker, range(12)))
    assert len(set(ids)) == 1
    assert inventory_service.query(shop["room_type"].id, START).online_sold == 1


def test_two_orders_racing_for_one_room_have_one_winner(
    shop, order_service, payment_service, room_service, store_service
):
    orders = [place(shop, order_service, f"room-{n}") for n in range(2)]
    for order in orders:
        payment_service.pay(payment_service.create_payment(shop["customer"], order.id).pay_no)
    room = store_service.list_rooms(shop["room_type"].id)[0]
    barrier = Barrier(2)

    def assign(order):
        barrier.wait(timeout=10)
        try:
            room_service.assign_room(shop["front"], order.id, room.id)
            return True
        except ConflictError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(assign, orders)) == 1


def test_payment_cancel_race_preserves_inventory_and_money(
    shop, wired_order_service, payment_service, inventory_service, database
):
    for index in range(5):
        order = place(shop, wired_order_service, f"cancel-pay-{index}")
        payment = payment_service.create_payment(shop["customer"], order.id)
        barrier = Barrier(2)

        def cancel():
            barrier.wait(timeout=10)
            return wired_order_service.cancel_order(shop["customer"], order.id)

        def pay():
            barrier.wait(timeout=10)
            return payment_service.pay(payment.pay_no)

        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(cancel)
            b = pool.submit(pay)
            a.result(timeout=15)
            b.result(timeout=15)
        assert (
            wired_order_service.get_order(shop["customer"], order.id).status
            is OrderStatus.CANCELLED
        )
        assert inventory_service.query(shop["room_type"].id, START).online_sold == 0
        with UnitOfWork(database) as conn:
            refunds = conn.execute(
                "SELECT COALESCE(SUM(amount_cents), 0) FROM refund WHERE order_id = ?", (order.id,)
            ).fetchone()[0]
            differences = conn.execute(
                "SELECT COUNT(*) FROM reconciliation WHERE payment_id = ?", (payment.id,)
            ).fetchone()[0]
        assert refunds == payment.amount_cents or differences > 0


def test_unpriced_large_date_range_is_rejected_before_allocating_locks(
    shop, order_service, database, monkeypatch
):
    def forbidden(*args, **kwargs):
        raise AssertionError("未定价的超长日期区间不应分配大量锁")

    monkeypatch.setattr(database, "price_locks_for", forbidden)
    with pytest.raises(ValidationError):
        order_service.create_order(
            shop["customer"],
            store_id=shop["store"].id,
            request_no="huge-range",
            items=[RoomRequest(shop["room_type"].id, 1)],
            check_in=START,
            check_out=date(2099, 1, 1),
        )


def test_expired_lock_starts_a_new_failure_window(account_service, clock):
    account_service.register_customer("再次锁定", "13800000008", "secret1")
    for _ in range(5):
        with pytest.raises(ValidationError):
            account_service.login("13800000008", "wrong")
    clock.advance(minutes=16)
    for _ in range(5):
        with pytest.raises(ValidationError):
            account_service.login("13800000008", "wrong")
    with pytest.raises(PermissionDenied):
        account_service.login("13800000008", "secret1")


def test_concurrent_modifications_do_not_silently_overwrite(
    shop, order_service, payment_service, monkeypatch
):
    from datetime import timedelta

    order = place(shop, order_service)
    payment_service.pay(payment_service.create_payment(shop["customer"], order.id).pay_no)
    barrier = Barrier(2)
    original = order_service._price_locks

    def synchronize(*args):
        barrier.wait(timeout=10)
        return original(*args)

    monkeypatch.setattr(order_service, "_price_locks", synchronize)

    def modify(offset):
        try:
            order_service.modify_order(
                shop["customer"],
                order.id,
                items=[RoomRequest(shop["room_type"].id, 1)],
                check_in=START + timedelta(days=offset),
                check_out=END + timedelta(days=offset),
            )
            return "ok"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(modify, (1, 2)))
    assert sorted(results) == ["conflict", "ok"]
