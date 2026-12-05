"""带数据的界面动作探测：审批通过/驳回、停用店长、打扫完成、前台开单。"""

from __future__ import annotations

import tkinter.messagebox as mb
from datetime import date, timedelta
from pathlib import Path

PROBLEMS: list[str] = []
mb.showinfo = lambda *a, **k: None
mb.showwarning = lambda *a, **k: PROBLEMS.append(f"warning {a[:2]}")
mb.showerror = lambda *a, **k: PROBLEMS.append(f"error {a[:2]}")
mb.askstring = lambda *a, **k: "打扫完成"
mb.askinteger = lambda *a, **k: 5

from hotel.context import build_services  # noqa: E402
from hotel.core.ids import new_id  # noqa: E402
from hotel.m01_account.model import Role  # noqa: E402
from hotel.m02_store.model import RoomStatus  # noqa: E402
from hotel.m05_order.service import RoomRequest  # noqa: E402
from hotel.ui import frontdesk_extra, manager_extra, platform  # noqa: E402
from hotel.ui.app import App  # noqa: E402

TMP = Path("data/probe_ui.db")


def main() -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = TMP.with_name(TMP.name + suffix) if suffix else TMP
        if candidate.exists():
            candidate.unlink()

    services = build_services(TMP)
    area = services.store.create_area("片区")
    store = services.store.create_store(area.id, "门店", "南京", "新街口")
    room_type = services.store.create_room_type(store.id, "大床房", "大床", 2)
    services.store.add_rooms(room_type.id, ["101", "102"])
    services.account.bootstrap_staff(
        name="片区", phone="13900000001", password="secret1",
        role=Role.AREA_MANAGER, area_id=area.id,
    )

    services.account.bootstrap_staff(
        name="店长", phone="13900000002", password="secret1",
        role=Role.STORE_MANAGER, store_id=store.id,
    )
    services.account.bootstrap_staff(
        name="前台", phone="13900000003", password="secret1",
        role=Role.FRONT_DESK, store_id=store.id,
    )
    services.account.register_customer("张三", "13800000001", "secret1")

    area_s = services.account.login("13900000001", "secret1")
    manager = services.account.login("13900000002", "secret1")
    front = services.account.login("13900000003", "secret1")
    customer = services.account.login("13800000001", "secret1")
    services.pricing.set_price_range(
        area_s, store_id=store.id, effective_date=date(2026, 1, 1),
        min_cents=20000, max_cents=80000,
    )
    today = date.today()
    services.pricing.set_prices(
        manager, room_type_id=room_type.id, start=today, end=today + timedelta(days=5),
        price_cents=50000,
    )

    order = services.order.create_order(
        customer, store_id=store.id, request_no=new_id("req"),
        items=[RoomRequest(room_type.id, 1)],
        check_in=today, check_out=today + timedelta(days=2),
    )
    payment = services.payment.create_payment(customer, order.id)
    services.payment.pay(payment.pay_no)
    services.pricing.request_price_change(
        front, room_type_id=room_type.id, on_date=today, new_cents=55000
    )
    services.order.request_cancel(front, order.id, "顾客来电")

    app = App(services)
    app.geometry("1180x760+40+30")
    for _ in range(4):
        app.update_idletasks()
        app.update()

    # ---- 店长：审批中心三个页签各点一次通过 ----
    app.after_login(manager)
    app.update()
    app.show(manager_extra.ApprovalScreen)
    app.update()
    approval = app.content.winfo_children()[0]
    for tab_index in (0, 1, 2):
        approval.notebook.select(tab_index)
        app.update()
        tree = (approval.price_tree, approval.cancel_tree, approval.modify_tree)[tab_index]
        rows = tree.get_children()
        if rows:
            tree.selection_set(rows[0])
            approval.approve()
            app.update()

    # ---- 片区：停用一名店长 ----
    app.after_login(area_s)
    app.update()
    app.show(platform.RosterScreen)
    app.update()
    roster = app.content.winfo_children()[0]
    roster.refresh()
    rows = roster.tree.get_children()
    if rows:
        roster.tree.selection_set(rows[0])
        roster.disable()
        app.update()

    # ---- 前台：打扫完成 + 前台开单 ----
    app.after_login(front)
    app.update()
    # 先造一个待打扫房间
    room = services.store.list_rooms(room_type.id)[0]
    services.room.change_room_status(front, room.id, RoomStatus.REPAIRING, repair_until=today)
    services.room.change_room_status(front, room.id, RoomStatus.FREE)
    with services.database.connect() as conn:
        conn.execute("UPDATE room SET status = 'CLEANING' WHERE id = ?", (room.id,))
        conn.commit()

    app.show(frontdesk_extra.HousekeepingScreen)
    app.update()
    housekeeping = app.content.winfo_children()[0]
    housekeeping.refresh()
    rows = housekeeping.tree.get_children()
    if rows:
        housekeeping.tree.selection_set(rows[0])
        housekeeping.finish()
        app.update()

    app.show(frontdesk_extra.WalkInScreen)
    app.update()
    walkin = app.content.winfo_children()[0]
    walkin.phone.set("13800000001")
    walkin.lookup()
    with services.database.connect() as conn:
        conn.execute(
            "UPDATE daily_inventory SET offline_reserved = 2 WHERE room_type_id = ?"
            " AND inv_date = ?",
            (room_type.id, today.isoformat()),
        )
        conn.execute(
            "UPDATE daily_inventory SET online_limit = online_limit - 2"
            " WHERE room_type_id = ? AND inv_date = ?",
            (room_type.id, today.isoformat()),
        )
        conn.commit()
    walkin.create()
    app.update()

    app.destroy()
    if PROBLEMS:
        print("发现的问题：")
        for item in PROBLEMS:
            print(" -", item)
        raise SystemExit(1)
    print("界面动作探测通过")


if __name__ == "__main__":
    main()
