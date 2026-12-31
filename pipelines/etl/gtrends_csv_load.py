"""Load manually exported Google Trends CSVs (geo=IN). Data source: Google Trends.

Name each export ``<topic_slug>.csv``. A multi-term export also works when each column's term
matches a topic slug (``gel sunscreen: (India)`` does not; ``yoga routine: (India)`` does).
"""

from __future__ import annotations

import argparse
import csv
import re
from datetime import date, datetime, timedelta
from itertools import pairwise
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT
from app.seed import seed_catalog, sync_engine
from app.services.trend_scout.topics import TOPIC_BY_SLUG
from pipelines.etl.trend_store import upsert_weekly


def _parse_day(raw: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw.strip()[:10], fmt).date()
        except ValueError:
            continue
    return None


def _slugify(term: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", term.split(":")[0].lower()).strip("_")


def parse_export(path: Path) -> dict[str, dict[date, float]]:
    """Return ``{topic_slug: {monday: index}}`` for one export."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [r for r in csv.reader(handle) if r]
    head = next(
        (i for i, r in enumerate(rows) if r[0].strip().lower() in {"week", "time", "day"}), None
    )
    if head is None or len(rows[head]) < 2:
        raise ValueError(f"{path.name}: not a Google Trends 'interest over time' export")
    header = rows[head]
    if any("(" in h and "india" not in h.lower() for h in header[1:]):
        raise ValueError(f"{path.name}: export must be limited to India (geo=IN)")
    slugs = [path.stem] if len(header) == 2 else [_slugify(h) for h in header[1:]]
    unknown = [s for s in slugs if s not in TOPIC_BY_SLUG]
    if unknown:
        raise ValueError(f"{path.name}: unknown topic slug(s) {unknown}")

    days: list[date] = []
    out: dict[str, dict[date, float]] = {s: {} for s in slugs}
    for row in rows[head + 1 :]:
        day = _parse_day(row[0])
        if day is None:
            continue
        days.append(day)
        # Google weeks start on Sunday; store the Monday inside the same week.
        monday = day + timedelta(days=(7 - day.weekday()) % 7)
        for slug, raw in zip(slugs, row[1:], strict=False):
            value = raw.strip()
            if value:
                out[slug][monday] = 0.5 if value.startswith("<") else float(value)
    if len(days) < 2 or any((b - a).days != 7 for a, b in pairwise(days)):
        raise ValueError(f"{path.name}: expected weekly rows; choose a 1-5 year range")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=REPO_ROOT / "data" / "trends_csv")
    args = parser.parse_args()
    files = sorted(args.dir.glob("*.csv"))
    if not files:
        raise SystemExit(f"No CSV exports found in {args.dir}")
    with Session(sync_engine()) as session, session.begin():
        seed_catalog(session)
        for path in files:
            for slug, values in parse_export(path).items():
                print(f"{slug}: {upsert_weekly(session, slug, 'gtrends_index', values)} weeks")


if __name__ == "__main__":
    main()
