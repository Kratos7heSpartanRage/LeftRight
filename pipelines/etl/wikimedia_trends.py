"""Load weekly human pageviews (Wikimedia Analytics API, CC0) into ``topic_trends``."""

from __future__ import annotations

import argparse
import os
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from sqlalchemy.orm import Session

from app.seed import seed_catalog, sync_engine
from app.services.trend_scout.topics import TOPICS
from pipelines.etl.trend_store import upsert_weekly

BASE = (
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user"
)
MAX_CONCURRENCY = 3


def to_complete_weeks(daily: dict[date, float]) -> dict[date, float]:
    """Sum Monday-based weeks, keeping only weeks with all seven days present."""
    weeks: dict[date, list[float]] = defaultdict(list)
    for day, views in daily.items():
        weeks[day - timedelta(days=day.weekday())].append(views)
    return {w: sum(v) for w, v in weeks.items() if len(v) == 7}


def fetch_daily(client: httpx.Client, article: str, start: date, end: date) -> dict[date, float]:
    url = f"{BASE}/{quote(article, safe='')}/daily/{start:%Y%m%d}/{end:%Y%m%d}"
    for attempt in range(4):
        response = client.get(url)
        if response.status_code == 404:
            return {}
        if response.status_code == 403:
            raise SystemExit(
                "Wikimedia refused WIKIMEDIA_USER_AGENT; include a real contact in it."
            )
        if response.status_code == 429 or response.status_code >= 500:
            time.sleep(2**attempt)
            continue
        response.raise_for_status()
        return {
            datetime.strptime(i["timestamp"], "%Y%m%d%H").date(): float(i["views"])
            for i in response.json()["items"]
        }
    raise RuntimeError(f"Wikimedia kept refusing requests for {article}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weeks", type=int, default=104)
    args = parser.parse_args()
    load_dotenv()
    agent = os.getenv("WIKIMEDIA_USER_AGENT", "").strip()
    if not agent or "example.com" in agent:
        raise SystemExit("Set WIKIMEDIA_USER_AGENT to an identifying value with a contact.")

    end = datetime.now(UTC).date() - timedelta(days=1)
    start = end - timedelta(weeks=args.weeks, days=end.weekday())
    articles = sorted({t.article for t in TOPICS if t.article})
    with (
        httpx.Client(headers={"User-Agent": agent}, timeout=30) as client,
        ThreadPoolExecutor(MAX_CONCURRENCY) as pool,
    ):
        daily = dict(
            zip(
                articles,
                pool.map(lambda a: fetch_daily(client, a, start, end), articles),
                strict=True,
            )
        )
    with Session(sync_engine()) as session, session.begin():
        seed_catalog(session)
        for t in TOPICS:
            if t.article:
                n = upsert_weekly(
                    session, t.slug, "wikimedia_views", to_complete_weeks(daily[t.article])
                )
                print(f"{t.slug}: {n} weeks" if n else f"{t.slug}: no data for {t.article}")


if __name__ == "__main__":
    main()
