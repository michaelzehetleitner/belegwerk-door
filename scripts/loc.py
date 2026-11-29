"""Line budget: every module ≤ 700 lines, the package ≤ 3,000."""

from pathlib import Path

FILE_BUDGET, PACKAGE_BUDGET = 700, 3_000  # package raised 2026-08-25 at 2,399
paths = sorted(Path(__file__).resolve().parent.parent.glob("src/belegwerk_door/*.py"))
counts = {path.name: len(path.read_text(encoding="utf-8").splitlines()) for path in paths}
for name, count in sorted(counts.items(), key=lambda item: -item[1]):
    print(f"{'OVER' if count > FILE_BUDGET else '  ok'}  {count:5d}  {name}")
total = sum(counts.values())
print(
    f"{'OVER' if total > PACKAGE_BUDGET else '  ok'}  {total:5d}  package total (budget {PACKAGE_BUDGET})"
)
raise SystemExit(1 if total > PACKAGE_BUDGET or max(counts.values()) > FILE_BUDGET else 0)
