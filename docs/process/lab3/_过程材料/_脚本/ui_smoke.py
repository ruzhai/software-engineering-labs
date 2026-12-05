"""界面冒烟测试：不进入 mainloop，把每个界面构造一遍并触发主要操作。"""

from __future__ import annotations

import tkinter.messagebox as mb
from datetime import date, timedelta

ERRORS: list[str] = []

mb.showinfo = lambda *a, **k: None
mb.showwarning = lambda *a, **k: ERRORS.append(f"WARN {a[:2]}")
mb.showerror = lambda *a, **k: ERRORS.append(f"ERROR {a[:2]}")
mb.askstring = lambda *a, **k: "测试原因"
mb.askinteger = lambda *a, **k: 5

from hotel.context import build_services  # noqa: E402
from hotel.ui import customer, frontdesk, manager  # noqa: E402
from hotel.ui.app import App  # noqa: E402


def screen(app):
    return app.body.winfo_children()[0]


def main() -> None:
    services = build_services()
    app = App(services)
    app.update()

    # ---- 顾客 ----
    app.after_login(services.account.login("13800000001", "secret1"))
    app.update()
    query = screen(app)
    query.city.set("南京")
    query.check_in.set(date.today().isoformat())
    query.check_out.set((date.today() + timedelta(days=1)).isoformat())
    query.guests.set("2")
    query.search()
    app.update()

    result = screen(app)
    rows = result.tree.get_children()
    assert rows, "查询结果为空"
    result.tree.selection_set(rows[0])
    result.choose()
    app.update()

    order_screen = screen(app)
    order_screen.submit()
    app.update()

    payment_screen = screen(app)
    payment_screen.pay()
    app.update()
    assert isinstance(screen(app), customer.CustomerOrdersScreen)

    orders_screen = screen(app)
    orders_screen.refresh()
    app.update()
    print("顾客端 OK")

    # ---- 前台 ----
    app.after_login(services.account.login("13900000003", "secret1"))
    app.update()
    board = screen(app)
    assert isinstance(board, frontdesk.BoardScreen)
    board.refresh()
    app.update()

    app.show(frontdesk.CheckInScreen)
    app.update()
    checkin = screen(app)
    checkin.refresh()
    rows = checkin.tree.get_children()
    if rows:
        checkin.tree.selection_set(rows[0])
        checkin.check_in()
        app.update()

    app.show(frontdesk.CheckOutScreen)
    app.update()
    checkout = screen(app)
    checkout.refresh()
    rows = checkout.tree.get_children()
    if rows:
        checkout.tree.selection_set(rows[0])
        checkout.check_out()
        app.update()
    print("前台端 OK")

    # ---- 店长 ----
    app.after_login(services.account.login("13900000002", "secret1"))
    app.update()
    pricing = screen(app)
    assert isinstance(pricing, manager.PricingScreen)
    pricing.save_price()
    app.update()
    pricing.refresh()
    app.update()
    print("店长端 OK")

    app.destroy()
    if ERRORS:
        print("失败项：")
        for item in ERRORS:
            print(" ", item)
        raise SystemExit(1)
    print("界面冒烟通过")


if __name__ == "__main__":
    main()
