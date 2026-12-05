"""数据库升级、重启持久化和真实约束检查。"""

from hotel.core.db import UnitOfWork
from hotel.context import build_services
from hotel.m05_order.service import RoomRequest


def test_restart_preserves_users_orders_and_database_integrity(
    shop, database, order_service, clock
):
    order = order_service.create_order(
        shop["customer"],
        store_id=shop["store"].id,
        request_no="restart",
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=clock.today(),
        check_out=clock.today().fromordinal(clock.today().toordinal() + 1),
    )
    restarted = build_services(database.path, clock)
    customer = restarted.account.login("13800000001", "secret1")
    assert restarted.order.get_order(customer, order.id).total_cents == 50000
    with UnitOfWork(restarted.database) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_old_schema_upgrade_classifies_offline_orders(
    shop, database, order_service, inventory_service, clock
):
    from datetime import timedelta

    start = clock.today()
    inventory_service.set_offline_reserved(
        shop["manager"], room_type_id=shop["room_type"].id, on_date=start, reserved=1
    )
    order = order_service.create_walk_in_order(
        shop["front"],
        store_id=shop["store"].id,
        customer_id=shop["customer"].user_id,
        request_no="legacy-offline",
        items=[RoomRequest(shop["room_type"].id, 1)],
        check_in=start,
        check_out=start + timedelta(days=1),
    )
    with UnitOfWork(database) as conn:
        conn.execute("ALTER TABLE orders DROP COLUMN sales_channel")
        conn.execute("UPDATE schema_version SET version = 1")
    restarted = build_services(database.path, clock)
    assert restarted.order.get_order(shop["front"], order.id).sales_channel == "OFFLINE"
    restarted.order.cancel_order(shop["front"], order.id)
    assert restarted.inventory.query(shop["room_type"].id, start).offline_sold == 0


def test_interrupted_migration_does_not_leave_partially_upgraded_schema(tmp_path, monkeypatch):
    import pytest
    from hotel.core.db import Database

    database = Database(tmp_path / "migration.db")
    database.initialize()
    with UnitOfWork(database) as conn:
        conn.execute("ALTER TABLE orders DROP COLUMN sales_channel")
        conn.execute("UPDATE schema_version SET version = 1")
    connect = database.connect

    class InterruptedConnection:
        def __init__(self):
            self.conn = connect()

        def execute(self, sql, *args):
            if sql.startswith("UPDATE orders SET sales_channel"):
                raise RuntimeError("模拟升级中断")
            return self.conn.execute(sql, *args)

        def __getattr__(self, name):
            return getattr(self.conn, name)

    monkeypatch.setattr(database, "connect", InterruptedConnection)
    with pytest.raises(RuntimeError):
        database.initialize()
    conn = connect()
    try:
        assert "sales_channel" not in {
            row["name"] for row in conn.execute("PRAGMA table_info(orders)")
        }
    finally:
        conn.close()
    monkeypatch.setattr(database, "connect", connect)
    database.initialize()
