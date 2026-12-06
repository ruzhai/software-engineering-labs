# Mathematical abstraction of InventoryRepository.try_reserve_online.
# SQL comparison/update is translated; SQLite transactions/concurrency are excluded.
import random

limit: int = random.randint(0, 100)
sold: int = random.randint(0, 100)
qty: int = random.randint(1, 100)
__ESBMC_assume(sold <= limit)
if sold + qty <= limit:
    sold = sold + qty
assert sold >= 0 and sold <= limit
