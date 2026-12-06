"""Atheris harness: quantity text at the real SQLite inventory service seam.

Expected ValidationError is normal rejection. Any uncaught exception, or a
successful reservation that violates the inventory invariant, is a failure.
Every iteration rolls back, so generated inputs cannot contaminate later cases.
"""

import os
import sys
from pathlib import Path
import tempfile

import atheris

ROOT = Path(os.environ.get("LAB4_PROJECT_ROOT", Path(__file__).resolve().parents[2]))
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


def _row() -> tuple[int, int, int, int]:
    row = CONN.execute(
        "SELECT online_limit, online_sold, offline_reserved, offline_sold"
        " FROM daily_inventory WHERE room_type_id = ? AND inv_date = ?",
        (RT.id, DAY.isoformat()),
    ).fetchone()
    assert row is not None
    return tuple(row)


def _check_online_reservation(qty: int) -> str:
    before = _row()
    try:
        accepted = INVENTORY.reserve_online(CONN, RT.id, DAY, qty)
    except ValidationError:
        assert _row() == before, "rejected input changed inventory"
        return "business_rejection"
    after = _row()
    if accepted:
        assert after[0] == before[0], (before, after, qty)
        assert after[1] == before[1] + qty, (before, after, qty)
        assert after[1] <= after[0], (before, after, qty)
        assert after[2:] == before[2:], (before, after, qty)
    else:
        assert after == before, "failed reservation changed inventory"
    return "accepted" if accepted else "rejected_by_capacity"


def _check_sequence(values: list[int]) -> None:
    first, release, second = values
    before = _row()
    accepted = INVENTORY.reserve_online(CONN, RT.id, DAY, first)
    middle = _row()
    if accepted:
        assert middle[1] == before[1] + first and middle[1] <= middle[0]
    else:
        assert middle == before
    INVENTORY.release_online(CONN, RT.id, DAY, release)
    after_release = _row()
    assert 0 <= after_release[1] <= middle[1]
    rebooked = INVENTORY.reserve_online(CONN, RT.id, DAY, second)
    final = _row()
    if rebooked:
        assert final[1] == after_release[1] + second and final[1] <= final[0]
    else:
        assert final == after_release


def save_failure(data: bytes) -> None:
    import hashlib

    target = Path(__file__).resolve().parent / "failures"
    target.mkdir(exist_ok=True)
    name = hashlib.sha256(data).hexdigest()[:16]
    (target / name).write_bytes(data)


def check_reservation(qty: int, sample: bytes) -> str:
    """Run one reservation, return 'business_rejection' or the reservation outcome."""
    CONN.execute("BEGIN IMMEDIATE")
    try:
        result = _check_online_reservation(qty)
    except AssertionError:
        save_failure(sample)
        raise
    finally:
        CONN.rollback()
    return result


def check_sequence(values: list[int], sample: bytes) -> None:
    CONN.execute("BEGIN IMMEDIATE")
    try:
        _check_sequence(values)
    except AssertionError:
        save_failure(sample)
        raise
    finally:
        CONN.rollback()


@atheris.instrument_func
def test_one_input(data):
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        return
    if text.startswith("s:"):
        try:
            values = [int(part) for part in text[2:].split(",")]
        except ValueError:
            return
        if len(values) == 3 and all(1 <= value <= 100 for value in values):
            check_sequence(values, data)
        return
    try:
        qty = int(text)
    except ValueError:
        return
    check_reservation(qty, data)


if __name__ == "__main__":
    atheris.Setup(sys.argv, test_one_input)
    atheris.Fuzz()
