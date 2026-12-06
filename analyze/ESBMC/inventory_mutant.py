# INJ-01: SQL guard incorrectly allows one room beyond the limit.
import random

limit: int = random.randint(0, 100)
sold: int = random.randint(0, 100)
qty: int = random.randint(1, 100)
__ESBMC_assume(sold <= limit)
if sold + qty <= limit + 1:
    sold = sold + qty
assert sold >= 0 and sold <= limit
