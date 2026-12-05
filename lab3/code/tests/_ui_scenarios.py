"""真实 Tk 控件检查：页面显示、订房流程、输入和部分排房后的重试。"""

from datetime import date, timedelta
from tkinter import messagebox

import pytest

from hotel import seed
from hotel.context import build_services
from hotel.m05_order.model import OrderStatus
from hotel.m05_order.service import RoomRequest
from hotel.ui.app import App, nav_items
from hotel.ui.customer import OrderScreen, QueryScreen, PaymentScreen
from hotel.ui.frontdesk import CheckInScreen, CheckOutScreen


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(seed, "DEFAULT_DB_PATH", tmp_path / "hotel.db")
    seed.main()
    services = build_services(tmp_path / "hotel.db")
    window = App(services)
    errors = []
    warnings = []
    monkeypatch.setattr(messagebox, "showerror", lambda *args, **kwargs: errors.append(args))
    monkeypatch.setattr(messagebox, "showwarning", lambda *args, **kwargs: warnings.append(args))
    monkeypatch.setattr(messagebox, "showinfo", lambda *args, **kwargs: None)
    window.report_callback_exception = lambda *args: errors.append(args)
    window.audit_errors = errors
    window.audit_warnings = warnings
    try:
        window.update()
        yield window
        assert not errors, errors
    finally:
        window.destroy()


def page(app):
    app.update()
    result = app.content.winfo_children()[0]
    assert result.winfo_ismapped()
    assert result.winfo_width() > 200
    return result


@pytest.mark.parametrize("phone", ["13800000001", "13900000003", "13900000002", "13900000001"])
def test_role_pages_are_rendered(app, phone):
    login = page(app)
    actor = app.services.account.login(phone, "secret1")
    login._select_role(actor.role, phone)
    login.login()
    assert app.session == actor
    for _, screen in nav_items(actor.role):
        app.show(screen)
        page(app)


def prepare_order(app):
    app.after_login(app.services.account.login("13800000001", "secret1"))
    query = page(app)
    query.search()
    result = page(app)
    assert app.search_results
    result.book(app.search_results[0])
    return page(app)


def test_customer_checkout_and_frontdesk_flow(app):
    order_page = prepare_order(app)
    assert isinstance(order_page, OrderScreen)
    order_page.qty.set(2)
    order_page.submit()
    assert isinstance(page(app), PaymentScreen)
    order_id = app.current_order.id
    page(app).pay()
    customer = app.session
    assert app.services.order.get_order(customer, order_id).status is OrderStatus.CONFIRMED
    app.after_login(app.services.account.login("13900000003", "secret1"))
    app.show(CheckInScreen)
    checkin = page(app)
    row = next(key for key, order in checkin.orders.items() if order.id == order_id)
    checkin.tree.selection_set(row)
    checkin.check_in()
    assert app.services.order.get_order(customer, order_id).status is OrderStatus.CHECKED_IN
    app.show(CheckOutScreen)
    checkout = page(app)
    row = next(key for key, order in checkout.orders.items() if order.id == order_id)
    checkout.tree.selection_set(row)
    checkout.check_out()
    assert app.services.order.get_order(customer, order_id).status is OrderStatus.CHECKED_OUT
    assert not app.audit_warnings


def test_invalid_search_dates_stay_on_query_page(app):
    app.after_login(app.services.account.login("13800000001", "secret1"))
    query = page(app)
    query.check_out.set(query.check_in.get())
    query.search()
    assert isinstance(page(app), QueryScreen)
    assert app.audit_warnings


def test_order_total_updates_with_quantity(app):
    order_page = prepare_order(app)
    initial = order_page.summary_label.cget("text")
    order_page.qty.set(2)
    app.update()
    assert order_page.summary_label.cget("text") != initial
    from hotel.core.money import format_cents

    expected = sum(
        app.services.pricing.get_price(
            app.selected_room_type.room_type_id, date.today() + timedelta(days=offset)
        ).price_cents
        * 2
        for offset in range(2)
    )
    assert format_cents(expected) in order_page.summary_label.cget("text")


def test_invalid_quantity_is_validation_warning(app):
    order_page = prepare_order(app)
    order_page.qty.set("abc")
    order_page.submit()
    assert app.audit_warnings
    assert isinstance(page(app), OrderScreen)


def test_partial_assignment_can_finish_in_ui(app):
    customer = app.services.account.login("13800000001", "secret1")
    front = app.services.account.login("13900000003", "secret1")
    room_type = app.services.store.list_room_types_of_store(front.store_id)[0]
    order = app.services.order.create_order(
        customer,
        store_id=front.store_id,
        request_no="partial-ui",
        items=[RoomRequest(room_type.id, 2)],
        check_in=date.today(),
        check_out=date.today() + timedelta(days=1),
    )
    app.services.payment.pay(app.services.payment.create_payment(customer, order.id).pay_no)
    app.services.room.assign_room(
        front, order.id, app.services.store.list_rooms(room_type.id)[0].id
    )
    app.after_login(front)
    app.show(CheckInScreen)
    screen = page(app)
    screen.tree.selection_set(next(iter(screen.orders)))
    screen.check_in()
    assert app.services.order.get_order(customer, order.id).status is OrderStatus.CHECKED_IN
    assert not app.audit_warnings


def test_hot_room_booking_without_search(app):
    app.after_login(app.services.account.login("13800000001", "secret1"))
    query = page(app)
    item = app.services.store.list_room_types("南京", 2)[0]
    query.open_order(item)
    assert isinstance(page(app), OrderScreen)
    assert app.search_params["check_out"] > app.search_params["check_in"]


def test_walkin_customer_lookup_cannot_reuse_stale_customer(app):
    from hotel.ui.frontdesk_extra import WalkInScreen

    app.after_login(app.services.account.login("13900000003", "secret1"))
    app.show(WalkInScreen)
    screen = page(app)
    screen.phone.set("13800000001")
    screen.lookup()
    assert screen.customer_id
    screen.phone.set("13899999999")
    screen.lookup()
    assert screen.customer_id is None


@pytest.mark.parametrize("phone", ["13800000001", "13900000003", "13900000002", "13900000001"])
def test_empty_catalog_pages_and_buttons(app, phone, monkeypatch):
    import tkinter as tk
    from tkinter import ttk, simpledialog
    from hotel.core.db import UnitOfWork

    with UnitOfWork(app.services.database) as conn:
        for table in ("daily_price", "daily_inventory", "room", "room_type"):
            conn.execute(f"DELETE FROM {table}")
    monkeypatch.setattr(simpledialog, "askstring", lambda *args, **kwargs: None)
    monkeypatch.setattr(simpledialog, "askinteger", lambda *args, **kwargs: None)
    actor = app.services.account.login(phone, "secret1")
    app.after_login(actor)

    def buttons(widget):
        for child in widget.winfo_children():
            if isinstance(child, (tk.Button, ttk.Button)):
                yield child
            yield from buttons(child)

    for _, screen_class in nav_items(actor.role):
        app.show(screen_class)
        screen = page(app)
        for button in list(buttons(screen)):
            if button.winfo_exists():
                button.invoke()
                app.update()
    assert not app.audit_errors


def test_disabled_session_navigation_returns_to_login(app):
    from hotel.core.db import UnitOfWork
    from hotel.ui.manager import PricingScreen

    actor = app.services.account.login("13900000002", "secret1")
    app.after_login(actor)
    with UnitOfWork(app.services.database) as conn:
        conn.execute("UPDATE user SET status = 'DISABLED' WHERE id = ?", (actor.user_id,))
    app.nav_buttons[PricingScreen].invoke()
    app.update()
    assert app.session is None
    assert app.audit_warnings


def test_expired_payment_does_not_show_confirmed_success(app, monkeypatch):
    from datetime import datetime
    from hotel.core.clock import FakeClock

    infos = []
    monkeypatch.setattr(messagebox, "showinfo", lambda *args, **kwargs: infos.append(args))
    order_page = prepare_order(app)
    order_page.submit()
    screen = page(app)
    app.services.payment._clock = FakeClock(datetime.now() + timedelta(minutes=16))
    screen.pay()
    assert app.audit_warnings
    assert not infos


def test_disabled_session_refresh_returns_to_login(app):
    from hotel.core.db import UnitOfWork

    app.report_callback_exception = App.report_callback_exception.__get__(app, App)
    actor = app.services.account.login("13900000003", "secret1")
    app.after_login(actor)
    app.show(CheckInScreen)
    screen = page(app)
    with UnitOfWork(app.services.database) as conn:
        conn.execute("UPDATE user SET status = 'DISABLED' WHERE id = ?", (actor.user_id,))
    app.after(0, screen.refresh)
    app.update()
    assert app.session is None
    assert app.audit_warnings
