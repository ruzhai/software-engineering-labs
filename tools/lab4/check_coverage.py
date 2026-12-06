"""Check separate statement and branch rates, not only coverage.py's combined rate."""

import json
from pathlib import Path
import sys

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["totals"]
statement = data["covered_lines"] / data["num_statements"] if data["num_statements"] else 0
branch = data["covered_branches"] / data["num_branches"] if data["num_branches"] else 0
print(f"statements={statement:.2%}, branches={branch:.2%}")
if statement < 0.9 or branch < 0.85:
    raise SystemExit("M4 coverage below the declared 90% statement / 85% branch goals")
