"""在普通 wheel 安装的隔离环境中，从无数据库目录验证部署与启动。"""

import sqlite3
from pathlib import Path

import hotel
from hotel.context import build_services
from hotel.ui.app import App, nav_items


def main():
    installed = Path(hotel.__file__).resolve()
    assert "site-packages" in str(installed), installed
    db_path = Path("data/hotel.db")
    assert db_path.exists()
    with sqlite3.connect(db_path) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        for table, expected in (("store", 2), ("room_type", 4), ("room", 28), ("user", 6)):
            actual = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert actual == expected, (table, actual)
    services = build_services(db_path)
    app = App(services)
    try:
        app.update()
        for phone in ("13800000001", "13900000003", "13900000002", "13900000001"):
            actor = services.account.login(phone, "secret1")
            app.after_login(actor)
            for _, screen in nav_items(actor.role):
                app.show(screen)
                app.update()
                content = app.content.winfo_children()[0]
                assert content.winfo_ismapped() and content.winfo_width() > 200
            app.show_login()
    finally:
        app.destroy()
    print("PASS: wheel import, seed data, SQLite integrity, four-role Tk pages")


if __name__ == "__main__":
    main()
