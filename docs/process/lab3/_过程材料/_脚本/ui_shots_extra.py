"""补充截图：注册、异常与待办状态。运行目录必须是 lab3/code。"""

from __future__ import annotations

import time
import tkinter as tk
import tkinter.messagebox as mb
from datetime import date, datetime, time as clock_time, timedelta
from pathlib import Path

from PIL import ImageGrab

ERRORS: list[str] = []
mb.showinfo = lambda *a, **k: None
mb.showwarning = lambda *a, **k: ERRORS.append(f"WARN {a[:2]}")
mb.showerror = lambda *a, **k: ERRORS.append(f"ERROR {a[:2]}")
mb.askstring = lambda *a, **k: "测试原因"
mb.askinteger = lambda *a, **k: 5

from hotel.context import build_services  # noqa: E402
from hotel.core.clock import FakeClock  # noqa: E402
from hotel.core.ids import new_id  # noqa: E402
from hotel.m02_store.model import RoomStatus  # noqa: E402
from hotel.m05_order.service import RoomRequest  # noqa: E402
from hotel.ui import customer, frontdesk, frontdesk_extra, manager_extra  # noqa: E402
from hotel.ui.app import App  # noqa: E402

OUT = Path("docs/process/lab3/_过程材料/界面截图")


def screen(app):
    return app.content.winfo_children()[0]


def _capture(app, win, name: str) -> None:
    for _ in range(3):
        app.update_idletasks()
        app.update()
        time.sleep(0.06)
    x, y = win.winfo_rootx(), win.winfo_rooty()
    w, h = win.winfo_width(), win.winfo_height()
    full = ImageGrab.grab(all_screens=True)
    sx = full.width / app.winfo_screenwidth()
    sy = full.height / app.winfo_screenheight()
    box = (int(x * sx), int(y * sy), int((x + w) * sx), int((y + h) * sy))
    full.crop(box).save(OUT / f"{name}.png")
    print("shot", name)


def shot(app, name: str) -> None:
    current = screen(app)
    if not current.winfo_ismapped() or current.winfo_width() < 200:
        raise SystemExit(f"界面没有渲染出来：{name}")
    _capture(app, app, name)


def login(app, services, phone: str) -> None:
    app.after_login(services.account.login(phone, "secret1"))
    app.update()


def main() -> None:
    services = build_services()
    app = App(services)
    app.geometry("1180x760+60+40")
    app.attributes("-topmost", True)
    for _ in range(5):
        app.update_idletasks()
        app.update()
        time.sleep(0.1)

    today = date.today()

    # ---------- 注册弹窗 ----------
    login_screen = screen(app)
    login_screen.open_register()
    app.update()
    dialogs = [
        w for w in login_screen.winfo_children() if isinstance(w, tk.Toplevel)
    ]
    if dialogs:
        dialog = dialogs[0]
        dialog.attributes("-topmost", True)
        _capture(app, dialog, "22_注册顾客账号")
        dialog.destroy()

    # ---------- 顾客：无结果 / 已取消 ----------
    login(app, services, "13800000001")
    customer_session = app.session
    query = screen(app)
    query.city.set("北京")
    query.check_in.set(today.isoformat())
    query.check_out.set((today + timedelta(days=1)).isoformat())
    query.guests.set("2")
    query.search()
    app.update()
    shot(app, "23_顾客_查询无结果")

    with services.database.connect() as conn:
        first_store = conn.execute(
            "SELECT id FROM store WHERE name = '新街口店'"
        ).fetchone()["id"]
    room_type = services.store.list_room_types_of_store(first_store)[0]

    cancelled = services.order.create_order(
        customer_session,
        store_id=first_store,
        request_no=new_id("req"),
        items=[RoomRequest(room_type.id, 1)],
        check_in=today + timedelta(days=2),
        check_out=today + timedelta(days=3),
    )
    payment = services.payment.create_payment(customer_session, cancelled.id)
    services.payment.pay(payment.pay_no)
    services.order.cancel_order(customer_session, cancelled.id, "行程调整")
    app.show(customer.CustomerOrdersScreen)
    app.update()
    shot(app, "24_顾客_已取消订单")

    # ---------- 造一条 18:00 后的改期申请 ----------
    confirmed = services.order.create_order(
        customer_session,
        store_id=first_store,
        request_no=new_id("req"),
        items=[RoomRequest(room_type.id, 1)],
        check_in=today,
        check_out=today + timedelta(days=2),
    )
    payment = services.payment.create_payment(customer_session, confirmed.id)
    services.payment.pay(payment.pay_no)
    late_clock = FakeClock(datetime.combine(today, clock_time(19, 0)))
    late_services = build_services(clock=late_clock)
    late_session = late_services.account.login("13800000001", "secret1")
    late_services.order.request_modify(
        late_session,
        confirmed.id,
        items=[RoomRequest(room_type.id, 1)],
        check_in=today,
        check_out=today + timedelta(days=1),
    )

    # ---------- 消息中心：发送失败与重试 ----------
    services.channel.fail = True
    failed = services.order.create_order(
        customer_session,
        store_id=first_store,
        request_no=new_id("req"),
        items=[RoomRequest(room_type.id, 1)],
        check_in=today + timedelta(days=1),
        check_out=today + timedelta(days=2),
    )
    payment = services.payment.create_payment(customer_session, failed.id)
    services.payment.pay(payment.pay_no)
    services.channel.fail = False

    # ---------- 前台 ----------
    login(app, services, "13900000003")
    front_session = app.session
    services.order.request_cancel(front_session, failed.id, "顾客来电取消")

    app.show(manager_extra.MessageScreen)
    app.update()
    shot(app, "27_前台_消息中心_发送失败")

    services.notify.retry_failed()
    screen(app).refresh()
    app.update()
    shot(app, "28_前台_消息中心_重试成功")

    # 退房后房间进入待打扫
    front_type = services.store.list_room_types_of_store(front_session.store_id)[0]
    shop_order = services.order.create_order(
        customer_session,
        store_id=front_session.store_id,
        request_no=new_id("req"),
        items=[RoomRequest(front_type.id, 1)],
        check_in=today,
        check_out=today + timedelta(days=1),
    )
    payment = services.payment.create_payment(customer_session, shop_order.id)
    services.payment.pay(payment.pay_no)
    free_room = next(
        room
        for room in services.store.list_rooms(front_type.id)
        if room.status is RoomStatus.FREE
    )
    services.room.assign_room(front_session, shop_order.id, free_room.id)
    services.room.check_in(front_session, shop_order.id)
    services.room.check_out(front_session, shop_order.id)

    app.show(frontdesk_extra.HousekeepingScreen)
    app.update()
    shot(app, "29_前台_客房打扫_待打扫")

    app.show(manager_extra.AuditScreen)
    app.update()
    shot(app, "30_前台_操作日志")

    # ---------- 店长：审批中心两个页签 ----------
    login(app, services, "13900000002")
    app.show(manager_extra.ApprovalScreen)
    app.update()
    approval = screen(app)
    approval.notebook.select(1)
    app.update()
    shot(app, "25_店长_审批中心_取消申请")

    approval.notebook.select(2)
    app.update()
    shot(app, "26_店长_审批中心_改期申请")

    app.destroy()
    if ERRORS:
        print("操作中出现提示：")
        for item in ERRORS:
            print(" ", item)
        raise SystemExit(1)
    print("补充截图完成")


if __name__ == "__main__":
    main()
