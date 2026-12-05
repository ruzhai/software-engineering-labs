"""边界与运行时探测：空数据、无选中操作、精确时间点、极端输入、并发不变量。"""

from __future__ import annotations

import inspect
import threading
import tkinter.messagebox as mb
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as clock_time, timedelta
from pathlib import Path

PROBLEMS: list[str] = []
mb.showinfo = lambda *a, **k: None
mb.showwarning = lambda *a, **k: PROBLEMS.append(f"warning {a[:2]}")
mb.showerror = lambda *a, **k: PROBLEMS.append(f"error {a[:2]}")
mb.askstring = lambda *a, **k: "测试"
mb.askinteger = lambda *a, **k: 5

from hotel.context import build_services  # noqa: E402
from hotel.core.clock import FakeClock  # noqa: E402
from hotel.core.errors import AppError  # noqa: E402
from hotel.core.ids import new_id  # noqa: E402
from hotel.m01_account.model import Role  # noqa: E402
from hotel.m05_order.service import RoomRequest  # noqa: E402
from hotel.ui import app as app_module  # noqa: E402
from hotel.ui.app import App  # noqa: E402

TMP = Path("data/probe_boundary.db")


def fresh(path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = path.with_name(path.name + suffix) if suffix else path
        if candidate.exists():
            candidate.unlink()


def build_world(clock=None, with_rooms: bool = True):
    """每次全新一个库：一个片区、一家门店、一个房型、两名顾客账号等。"""
    fresh(TMP)
    services = build_services(TMP, clock=clock)
    area = services.store.create_area("片区")
    store = services.store.create_store(area.id, "门店", "南京", "新街口")
    services.account.bootstrap_staff(
        name="片区",
        phone="13900000001",
        password="secret1",
        role=Role.AREA_MANAGER,
        area_id=area.id,
    )
    services.account.bootstrap_staff(
        name="店长",
        phone="13900000002",
        password="secret1",
        role=Role.STORE_MANAGER,
        store_id=store.id,
    )
    services.account.bootstrap_staff(
        name="前台",
        phone="13900000003",
        password="secret1",
        role=Role.FRONT_DESK,
        store_id=store.id,
    )
    services.account.register_customer("张三", "13800000001", "secret1")
    room_type = None
    if with_rooms:
        room_type = services.store.create_room_type(store.id, "大床房", "大床", 2)
        services.store.add_rooms(room_type.id, ["101", "102"])
        area_session = services.account.login("13900000001", "secret1")
        manager = services.account.login("13900000002", "secret1")
        services.pricing.set_price_range(
            area_session,
            store_id=store.id,
            effective_date=date(2026, 1, 1),
            min_cents=20000,
            max_cents=80000,
        )
        services.pricing.set_prices(
            manager,
            room_type_id=room_type.id,
            start=date(2026, 11, 1),
            end=date(2026, 12, 31),
            price_cents=50000,
        )
    return services, {"area": area, "store": store, "room_type": room_type}


def probe_empty_ui() -> None:
    services, world = build_world(with_rooms=False)
    app = App(services)
    app.geometry("1180x760+40+30")
    for _ in range(4):
        app.update_idletasks()
        app.update()

    for phone in ("13800000001", "13900000003", "13900000002", "13900000001"):
        session = services.account.login(phone, "secret1")
        app.after_login(session)
        app.update()
        for label, screen_class in app_module.nav_items(session.role):
            try:
                app.show(screen_class)
                app.update()
                screen = app.content.winfo_children()[0]
                for name in (
                    "approve",
                    "reject",
                    "choose",
                    "detail",
                    "cancel",
                    "review",
                    "go_pay",
                    "check_in",
                    "check_out",
                    "mark_repairing",
                    "mark_fixed",
                    "mark_clean",
                    "finish",
                    "create",
                    "save_price",
                    "submit",
                    "disable",
                ):
                    handler = getattr(screen, name, None)
                    if callable(handler):
                        required = [
                            param
                            for param in inspect.signature(handler).parameters.values()
                            if param.default is inspect.Parameter.empty
                            and param.kind
                            in (
                                inspect.Parameter.POSITIONAL_ONLY,
                                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                            )
                        ]
                        if required:
                            continue
                        try:
                            handler()
                        except Exception as exc:  # noqa: BLE001
                            PROBLEMS.append(
                                f"{session.role.value}/{label}.{name} 抛异常 "
                                f"{type(exc).__name__}: {exc}"
                            )
            except Exception as exc:  # noqa: BLE001
                PROBLEMS.append(
                    f"{session.role.value}/{label} 构建失败 {type(exc).__name__}: {exc}"
                )
                traceback.print_exc()
    app.destroy()
    print("空库界面探测完成")


def probe_cancel_deadline() -> None:
    clock = FakeClock(datetime(2026, 11, 20, 18, 0))
    services, world = build_world(clock)
    customer = services.account.login("13800000001", "secret1")
    order = services.order.create_order(
        customer,
        store_id=world["store"].id,
        request_no="d-1800",
        items=[RoomRequest(world["room_type"].id, 1)],
        check_in=date(2026, 11, 20),
        check_out=date(2026, 11, 21),
    )
    try:
        services.order.cancel_order(customer, order.id, "整点")
        PROBLEMS.append("18:00 整点顾客仍可自助取消（应拒绝）")
    except AppError:
        pass


def probe_payment_timeout() -> None:
    for offset, should_expire in (
        (timedelta(minutes=15), False),
        (timedelta(minutes=15, seconds=1), True),
    ):
        clock = FakeClock(datetime(2026, 11, 15, 10, 0))
        services, world = build_world(clock)
        customer = services.account.login("13800000001", "secret1")
        order = services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no=new_id("req"),
            items=[RoomRequest(world["room_type"].id, 1)],
            check_in=date(2026, 11, 20),
            check_out=date(2026, 11, 21),
        )
        services.payment.create_payment(customer, order.id)
        clock.advance(seconds=offset.total_seconds())
        expired = services.payment.expire_unpaid_orders()
        if (expired == 1) != should_expire:
            PROBLEMS.append(f"支付超时边界 {offset} 期望释放={should_expire}，实际 {expired}")


def probe_no_show_bounds() -> None:
    for hour, minute, expected in ((21, 59, 0), (22, 0, 1)):
        clock = FakeClock(datetime(2026, 11, 20, 9, 0))
        services, world = build_world(clock)
        customer = services.account.login("13800000001", "secret1")
        order = services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no=new_id("req"),
            items=[RoomRequest(world["room_type"].id, 1)],
            check_in=date(2026, 11, 20),
            check_out=date(2026, 11, 21),
        )
        payment = services.payment.create_payment(customer, order.id)
        services.payment.pay(payment.pay_no)
        clock.set(datetime(2026, 11, 20, hour, minute))
        marked = services.payment.mark_no_show()
        if marked != expected:
            PROBLEMS.append(f"未到店边界 {hour}:{minute:02d} 期望 {expected}，实际 {marked}")


def probe_overdue_bounds() -> None:
    for hour, minute, expected in ((11, 59, 0), (12, 0, 1)):
        clock = FakeClock(datetime(2026, 11, 20, 9, 0))
        services, world = build_world(clock)
        customer = services.account.login("13800000001", "secret1")
        order = services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no=new_id("req"),
            items=[RoomRequest(world["room_type"].id, 1)],
            check_in=date(2026, 11, 20),
            check_out=date(2026, 11, 21),
        )
        payment = services.payment.create_payment(customer, order.id)
        services.payment.pay(payment.pay_no)
        clock.set(datetime(2026, 11, 20, 22, 5))
        services.payment.mark_no_show()
        clock.set(datetime(2026, 11, 21, hour, minute))
        released = services.payment.release_overdue_no_show()
        if released != expected:
            PROBLEMS.append(f"逾期释放边界 次日 {hour}:{minute:02d} 期望 {expected}，实际 {released}")


def probe_modify_and_range() -> None:
    clock = FakeClock(datetime(2026, 11, 20, 18, 0))
    services, world = build_world(clock)
    customer = services.account.login("13800000001", "secret1")
    manager = services.account.login("13900000002", "secret1")
    order = services.order.create_order(
        customer,
        store_id=world["store"].id,
        request_no=new_id("req"),
        items=[RoomRequest(world["room_type"].id, 1)],
        check_in=date(2026, 11, 20),
        check_out=date(2026, 11, 22),
    )
    payment = services.payment.create_payment(customer, order.id)
    services.payment.pay(payment.pay_no)
    try:
        services.order.modify_order(
            customer,
            order.id,
            items=[RoomRequest(world["room_type"].id, 1)],
            check_in=date(2026, 11, 20),
            check_out=date(2026, 11, 21),
        )
        PROBLEMS.append("18:00 整点改期降价未要求审批")
    except AppError:
        pass

    for cents in (20000, 80000):
        try:
            services.pricing.set_price(
                manager,
                room_type_id=world["room_type"].id,
                on_date=date(2026, 12, 1),
                price_cents=cents,
            )
        except AppError as exc:
            PROBLEMS.append(f"价格区间端点 {cents} 被拒: {exc}")
    for cents in (19999, 80001):
        try:
            services.pricing.set_price(
                manager,
                room_type_id=world["room_type"].id,
                on_date=date(2026, 12, 1),
                price_cents=cents,
            )
            PROBLEMS.append(f"价格区间外 {cents} 未被拒")
        except AppError:
            pass


def probe_input_edges() -> None:
    services, world = build_world()
    customer = services.account.login("13800000001", "secret1")
    cases = {
        "空请求号": lambda: services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no="  ",
            items=[RoomRequest(world["room_type"].id, 1)],
            check_in=date(2026, 11, 20),
            check_out=date(2026, 11, 21),
        ),
        "间数为 0": lambda: services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no="r0",
            items=[RoomRequest(world["room_type"].id, 0)],
            check_in=date(2026, 11, 20),
            check_out=date(2026, 11, 21),
        ),
        "离店早于入住": lambda: services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no="r1",
            items=[RoomRequest(world["room_type"].id, 1)],
            check_in=date(2026, 11, 21),
            check_out=date(2026, 11, 20),
        ),
        "入住日期在过去": lambda: services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no="r2",
            items=[RoomRequest(world["room_type"].id, 1)],
            check_in=date(2020, 1, 1),
            check_out=date(2020, 1, 2),
        ),
        "超出已设价区间": lambda: services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no="r3",
            items=[RoomRequest(world["room_type"].id, 1)],
            check_in=date(2027, 6, 1),
            check_out=date(2027, 6, 2),
        ),
        "不存在的房型": lambda: services.order.create_order(
            customer,
            store_id=world["store"].id,
            request_no="r4",
            items=[RoomRequest("no-such-type", 1)],
            check_in=date(2026, 11, 20),
            check_out=date(2026, 11, 21),
        ),
    }
    for name, call in cases.items():
        try:
            call()
            PROBLEMS.append(f"边界[{name}] 未被拒绝")
        except AppError:
            pass
        except Exception as exc:  # noqa: BLE001
            PROBLEMS.append(f"边界[{name}] 抛出非业务异常 {type(exc).__name__}: {exc}")


def probe_inventory_invariant() -> None:
    # 用固定时钟：房源价格只覆盖 2026-11 到 2026-12，用真实日期跑会超出价格区间。
    services, world = build_world(clock=FakeClock(datetime(2026, 11, 15, 9, 0)))
    customer = services.account.login("13800000001", "secret1")
    room_type_id = world["room_type"].id

    def worker(index: int) -> str:
        try:
            services.order.create_order(
                customer,
                store_id=world["store"].id,
                request_no=f"inv-{index}",
                items=[RoomRequest(room_type_id, 1)],
                check_in=date(2026, 11, 20),
                check_out=date(2026, 11, 21),
            )
            return "ok"
        except AppError:
            return "rejected"

    for round_index in range(3):
        with services.database.connect() as conn:
            conn.execute("DELETE FROM order_item")
            conn.execute("DELETE FROM occupancy")
            conn.execute("DELETE FROM orders")
            conn.execute("DELETE FROM request_ledger")
            conn.execute(
                "UPDATE daily_inventory SET online_sold = 0 WHERE room_type_id = ?",
                (room_type_id,),
            )
            conn.commit()
        barrier = threading.Barrier(40)

        def run(index: int) -> str:
            barrier.wait()
            return worker(index)

        with ThreadPoolExecutor(max_workers=40) as pool:
            results = list(pool.map(run, range(40)))
        ok = results.count("ok")
        with services.database.connect() as conn:
            sold = conn.execute(
                "SELECT online_sold FROM daily_inventory WHERE room_type_id = ?",
                (room_type_id,),
            ).fetchone()["online_sold"]
        if ok != 2 or sold != 2:
            PROBLEMS.append(f"第 {round_index + 1} 轮超卖检查失败：成功 {ok}，已售 {sold}")
    print("库存不变量检查完成")


def main() -> None:
    probe_empty_ui()
    probe_cancel_deadline()
    probe_payment_timeout()
    probe_no_show_bounds()
    probe_overdue_bounds()
    probe_modify_and_range()
    probe_input_edges()
    probe_inventory_invariant()
    if PROBLEMS:
        print("发现的问题：")
        for item in PROBLEMS:
            print(" -", item)
        raise SystemExit(1)
    print("边界探测全部通过")


if __name__ == "__main__":
    main()
