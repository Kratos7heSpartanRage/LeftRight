"""Idempotent seed: topic catalog, simulated creators, simulated trend history.

Run with ``python -m app.seed``. Simulated trend rows are only written for topics that have no
rows yet, and real loaders replace them.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta

import numpy as np
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.adapters.mocks import MOCK_CREATORS
from app.core.config import get_settings
from app.models.tables import Creator, TopicCatalog, TopicTrendRow
from app.services.trend_scout.topics import TOPICS

DEMO_WEEKS = 78


def sync_engine() -> Engine:
    return create_engine(get_settings().database_url_sync, pool_pre_ping=True)


def tier_for(followers: int) -> str:
    for limit, tier in ((10_000, "nano"), (100_000, "micro"), (500_000, "mid_tier")):
        if followers < limit:
            return tier
    return "macro" if followers < 2_000_000 else "mega"


def demo_series(slug: str, growth: float, weeks: int = DEMO_WEEKS) -> np.ndarray:
    """Flat noisy history that ends in a ramp whose pace matches ``growth`` per four weeks."""
    seed = int.from_bytes(hashlib.sha256(slug.encode()).digest()[:4], "big")
    rng = np.random.default_rng(seed)
    ramp = np.clip(np.arange(weeks) - (weeks - 14), 0, None)
    level = 40 * (1 + growth) ** (ramp / 4)
    return np.asarray(level * (1 + rng.normal(0, 0.015, weeks)), dtype=float)


def seed_catalog(session: Session) -> None:
    stmt = insert(TopicCatalog)
    session.execute(
        stmt.on_conflict_do_update(
            index_elements=["topic_slug"],
            set_={c: stmt.excluded[c] for c in ("category", "wikimedia_article", "keywords_json")},
        ),
        [
            {
                "topic_slug": t.slug,
                "display_name": t.slug.replace("_", " ").title(),
                "category": t.category,
                "wikimedia_article": t.article,
                "keywords_json": list(t.keywords),
            }
            for t in TOPICS
        ],
    )


def seed_simulated(session: Session, today: date) -> None:
    session.execute(
        insert(Creator).on_conflict_do_nothing(),
        [
            {
                "creator_id": c.creator_id,
                "platform": "youtube",
                "external_id_hash": f"simulated:{c.creator_id}",
                "display_alias": c.alias,
                "primary_topic_slug": c.topic,
                "tier": tier_for(c.followers),
                "latest_followers": c.followers,
                "median_recent_views": float(c.views[1]),
                "country_code": "IN",
                "is_simulated": True,
            }
            for c in MOCK_CREATORS
        ],
    )
    covered = set(session.scalars(select(TopicTrendRow.topic_slug).distinct()))
    last_week = today - timedelta(days=today.weekday() + 7)
    rows = [
        {
            "topic_slug": t.slug,
            "week_start": last_week - timedelta(weeks=DEMO_WEEKS - 1 - i),
            "geo_code": "IN",
            "gtrends_index": round(float(v), 3),
            "is_simulated": True,
        }
        for t in TOPICS
        if t.slug not in covered
        for i, v in enumerate(demo_series(t.slug, t.demo_growth))
    ]
    if rows:
        session.execute(insert(TopicTrendRow).on_conflict_do_nothing(), rows)


def main() -> None:
    with Session(sync_engine()) as session, session.begin():
        seed_catalog(session)
        seed_simulated(session, datetime.now(UTC).date())
    print("Seeded topic catalog, simulated creators and demo trends.")


if __name__ == "__main__":
    main()
