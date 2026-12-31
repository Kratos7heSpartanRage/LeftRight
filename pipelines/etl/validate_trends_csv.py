"""Validate manually exported Google Trends CSVs (geo=IN) without requiring a DB.

Checks the exact rules enforced by ``pipelines/etl/gtrends_csv_load.py``:
- Filename ``<topic_slug>.csv`` matches a canonical slug in ``topics.py``
- Header is an "interest over time" export (``Week`` / ``Time`` / ``Day``)
- Region is India (``geo=IN``)
- Rows are weekly (exact 7-day spacing) with enough history for Damped Holt (>=12 weeks)
"""

from __future__ import annotations

import csv
import re
import sys
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.services.trend_scout.topics import TOPIC_BY_SLUG  # noqa: E402


def _parse_day(raw: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw.strip()[:10], fmt).date()
        except ValueError:
            continue
    return None


def _slugify(term: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", term.split(":")[0].lower()).strip("_")


def validate_file(path: Path) -> tuple[bool, str]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = [r for r in csv.reader(handle) if r]
    except Exception as exc:
        return False, f"read error: {exc}"

    head = next(
        (i for i, r in enumerate(rows) if r[0].strip().lower() in {"week", "time", "day"}), None
    )
    if head is None or len(rows[head]) < 2:
        return False, "not a Google Trends 'interest over time' CSV"

    header = rows[head]
    if any("(" in h and "india" not in h.lower() for h in header[1:]):
        return False, f"must be limited to India (geo=IN), got header: {header[1:]}"

    slugs = [path.stem] if len(header) == 2 else [_slugify(h) for h in header[1:]]
    unknown = [s for s in slugs if s not in TOPIC_BY_SLUG]
    if unknown:
        return False, f"unknown topic slug(s): {unknown}"

    days: list[date] = []
    values: list[float] = []
    for row in rows[head + 1 :]:
        day = _parse_day(row[0])
        if day is None:
            continue
        days.append(day)
        raw = row[1].strip() if len(row) > 1 else ""
        if raw:
            values.append(0.5 if raw.startswith("<") else float(raw))

    if len(days) < 2:
        return False, f"too few rows ({len(days)})"
    if any((b - a).days != 7 for a, b in pairwise(days)):
        return False, "rows are not weekly (7-day spacing); export Past 12 months or Past 5 years"
    if len(days) < 12:
        return False, f"only {len(days)} weeks (need >=12 for Damped Holt)"
    if all(v <= 0.5 for v in values):
        return False, "all values are near zero (<1) — try a broader search term"

    return True, f"OK ({len(days)} weeks, {days[0]} -> {days[-1]}, slugs={slugs})"


def main() -> None:
    trends_dir = REPO_ROOT / "data" / "trends_csv"
    files = sorted(trends_dir.glob("*.csv"))
    if not files:
        print(f"No CSV files yet in {trends_dir}")
        print(f"Canonical topics available: {len(TOPIC_BY_SLUG)}")
        raise SystemExit(0)

    passed = 0
    for f in files:
        ok, msg = validate_file(f)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {f.name}: {msg}")
        if ok:
            passed += 1

    print(f"\nSummary: {passed}/{len(files)} CSVs valid.")
    if passed < len(files):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
