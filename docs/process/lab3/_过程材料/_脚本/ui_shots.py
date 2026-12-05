"""按真实使用顺序走一遍系统，并在每一步截图。运行目录必须是 lab3/code。"""

from __future__ import annotations

import time
import tkinter.messagebox as mb
from datetime import date, timedelta
from pathlib import Path

from PIL import ImageGrab

ERRORS: list[str] = []
mb.showinfo = lambda *a, **k: None
mb.showwarning = lambda *a, **k: ERRORS.append(f"WARN {a[:2]}")
mb.showerror = lambda *a, **k: ERRORS.append(f"ERROR {a[:2]}")
mb.askstring = lambda *a, **k: "测试原因"
mb.askinteger = lambda *a, **k: 5

from hotel.context import build_services  # noqa: E402
from hotel.core.ids import new_id  # noqa: E402
from hotel.m02_store.model import RoomStatus  # noqa: E402
from hotel.m05_order.service import RoomRequest  # noqa: E402
from hotel.ui import (  # noqa: E402
    customer,
    customer_extra,
    frontdesk,
    frontdesk_extra,
    manager,
    manager_extra,
    platform,
)
from hotel.ui.app import App  # noqa: E402

OUT = Path("docs/process/lab3/_过程材料/界面截图")
OUT.mkdir(parents=True, exist_ok=True)


def screen(app):
    return app.content.winfo_children()[0]


def shot(app, name: str) -> None:
    app.deiconify()
    app.lift()
    app.attributes("-topmost", True)
    for _ in range(3):
        app.update_idletasks()
        app.update()
        time.sleep(0.06)
    current = screen(app)
    if not current.winfo_ismapped() or current.winfo_width() < 200:
        raise SystemExit(f"界面没有渲染出来：{name}")
    x, y = app.winfo_rootx(), app.winfo_rooty()
    w, h = app.winfo_width(), app.winfo_height()
    full = ImageGrab.grab(all_screens=True)
    # Tk 用逻辑像素、截屏是物理像素；本机 150% 缩放，必须按比例换算。
    sx = full.width / app.winfo_screenwidth()
    sy = full.height / app.winfo_screenheight()
    box = (int(x * sx), int(y * sy), int((x + w) * sx), int((y + h) * sy))
    full.crop(box).save(OUT / f"{name}.png")
    print("shot", name)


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
    shot(app, "00_登录")

    today = date.today()
    check_in = today
    check_out = today + timedelta(days=2)

    # ---------- 顾客 ----------
    login(app, services, "13800000001")
    customer_session = app.session
    query = screen(app)
    query.city.set("南京")
    query.check_in.set(check_in.isoformat())
    query.check_out.set(check_out.isoformat())
    query.guests.set("2")
    shot(app, "01_顾客_房型查询")

    query.search()
    app.update()
    shot(app, "02_顾客_查询结果")

    if not app.search_results:
        raise SystemExit("查询结果为空")
    item = app.search_results[0]
    app.selected_room_type = item
    app.show(customer_extra.HotelDetailScreen)
    app.update()
    shot(app, "03_顾客_房型详情")

    screen(app).go_order()
    app.update()
    shot(app, "04_顾客_下单确认")

    screen(app).submit()
    app.update()
    shot(app, "05_顾客_支付")

    screen(app).pay()
    app.update()
    shot(app, "06_顾客_我的订单")

    # ---------- 前台 ----------
    login(app, services, "13900000003")
    front_session = app.session
    store_id = front_session.store_id
    room_types = services.store.list_room_types_of_store(store_id)

    free_room = next(
        room
        for room in services.store.list_rooms(room_types[0].id)
        if room.status is RoomStatus.FREE
    )
    services.room.change_room_status(
        front_session,
        free_room.id,
        RoomStatus.REPAIRING,
        repair_until=today + timedelta(days=3),
    )
    screen(app).refresh()
    app.update()
    shot(app, "07_前台_房态看板")

    app.show(frontdesk.CheckInScreen)
    app.update()
    checkin = screen(app)
    rows = checkin.tree.get_children()
    if rows:
        checkin.tree.selection_set(rows[0])
        checkin.check_in()
        app.update()
    shot(app, "08_前台_办理入住")

    app.show(frontdesk.CheckOutScreen)
    app.update()
    checkout = screen(app)
    rows = checkout.tree.get_children()
    if rows:
        checkout.tree.selection_set(rows[0])
        checkout.check_out()
        app.update()
    shot(app, "09_前台_办理退房")

    app.show(frontdesk_extra.HousekeepingScreen)
    app.update()
    shot(app, "10_前台_客房打扫")

    app.show(frontdesk_extra.WalkInScreen)
    app.update()
    walkin = screen(app)
    walkin.phone.set("13800000001")
    walkin.lookup()
    app.update()
    shot(app, "11_前台_前台开单")

    app.show(manager_extra.MessageScreen)
    app.update()
    shot(app, "12_前台_消息中心")

    services.pricing.request_price_change(
        front_session,
        room_type_id=room_types[0].id,
        on_date=check_in,
        new_cents=55000,
    )
    extra = services.order.create_order(
        customer_session,
        store_id=store_id,
        request_no=new_id("req"),
        items=[RoomRequest(room_types[0].id, 1)],
        check_in=check_in,
        check_out=today + timedelta(days=1),
    )
    payment = services.payment.create_payment(customer_session, extra.id)
    services.payment.pay(payment.pay_no)
    services.order.request_cancel(front_session, extra.id, "顾客来电取消")

    # ---------- 店长 ----------
    login(app, services, "13900000002")
    shot(app, "13_店长_改价与审批")

    app.show(manager_extra.ApprovalScreen)
    app.update()
    shot(app, "14_店长_审批中心")

    app.show(manager_extra.StoreStaffScreen)
    app.update()
    shot(app, "15_店长_本店员工")

    app.show(manager_extra.AuditScreen)
    app.update()
    shot(app, "16_店长_操作日志")

    # ---------- 顾客评价 ----------
    login(app, services, "13800000001")
    app.show(customer_extra.ReviewScreen)
    app.update()
    review = screen(app)
    rows = review.tree.get_children()
    if rows:
        review.tree.selection_set(rows[0])
        review.score.set(5)
        review.content.set("房间干净，前台办理很快")
        review.submit()
        app.update()
    shot(app, "17_顾客_提交评价")

    # ---------- 片区负责人 ----------
    login(app, services, "13900000001")
    shot(app, "18_片区_片区概览")

    app.show(platform.PriceRangeScreen)
    app.update()
    shot(app, "19_片区_价格区间")

    app.show(platform.RosterScreen)
    app.update()
    shot(app, "20_片区_店长名册")

    app.show(manager_extra.AuditScreen)
    app.update()
    shot(app, "21_片区_操作日志")

    app.destroy()
    if ERRORS:
        print("操作中出现提示：")
        for item in ERRORS:
            print(" ", item)
        raise SystemExit(1)
    print("全部界面走通，截图已保存到", OUT)


if __name__ == "__main__":
    main()
