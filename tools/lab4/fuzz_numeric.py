"""Structure-aware follow-up: most mutations remain meaningful integer strings."""

import atexit
import json
import random
import sys

import atheris
import fuzz_inventory

COUNTS = {"calls": 0, "parsed_integer": 0, "sqlite_attempts": 0, "business_rejections": 0}
REPORT_EVERY = 100_000


@atheris.instrument_func
def target(data):
    COUNTS["calls"] += 1
    if COUNTS["calls"] % REPORT_EVERY == 0:
        print("LAB4_COUNTS=" + json.dumps(COUNTS), flush=True)
    try:
        qty = int(data.decode("ascii"))
    except (ValueError, UnicodeDecodeError):
        return
    COUNTS["parsed_integer"] += 1
    fuzz_inventory.CONN.execute("BEGIN IMMEDIATE")
    try:
        try:
            fuzz_inventory.INVENTORY.reserve_online(
                fuzz_inventory.CONN, fuzz_inventory.RT.id, fuzz_inventory.DAY, qty
            )
        except fuzz_inventory.ValidationError:
            COUNTS["business_rejections"] += 1
        else:
            COUNTS["sqlite_attempts"] += 1
    finally:
        fuzz_inventory.CONN.rollback()


def mutate(data, max_size, seed):
    rng = random.Random(seed)
    choice = rng.randrange(3)
    if choice == 0:
        return str(rng.randint(-10, 20)).encode("ascii")[:max_size]
    if choice == 1:
        return str(rng.randrange(-(10**30), 10**30)).encode("ascii")[:max_size]
    return atheris.Mutate(data, max_size)


atexit.register(lambda: print("LAB4_COUNTS=" + json.dumps(COUNTS), flush=True))
atheris.Setup(sys.argv, target, custom_mutator=mutate)
atheris.Fuzz()
