"""Atheris harness: quantity text at the real SQLite inventory service seam.

Expected ValidationError is normal rejection. Raw SQLite/OverflowError is a failure.
Every iteration rolls back, so generated inputs cannot contaminate later cases.
"""

import sys
from pathlib import Path
import tempfile

import atheris

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
with atheris.instrument_imports():
    from datetime import date
    from hotel.core.db import Database
    from hotel.core.errors import ValidationError
    from hotel.m02_store.service import StoreService
    from hotel.m04_inventory.service import InventoryService

TEMP = tempfile.TemporaryDirectory(prefix="lab4-fuzz-")
DB = Database(Path(TEMP.name) / "fuzz.db")
DB.initialize()
STORES = StoreService(DB)
AREA = STORES.create_area("fuzz")
STORE = STORES.create_store(AREA.id, "test", "test", "test")
RT = STORES.create_room_type(STORE.id, "test", "single", 1)
STORES.add_rooms(RT.id, ["101", "102"])
INVENTORY = InventoryService(DB)
DAY = date(2026, 11, 20)
INVENTORY.query(RT.id, DAY)
CONN = DB.connect()


@atheris.instrument_func
def test_one_input(data):
    try:
        qty = int(data.decode("ascii"))
    except (ValueError, UnicodeDecodeError):
        return
    CONN.execute("BEGIN IMMEDIATE")
    try:
        try:
            INVENTORY.reserve_online(CONN, RT.id, DAY, qty)
        except ValidationError:
            pass
    finally:
        CONN.rollback()


if __name__ == "__main__":
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()
