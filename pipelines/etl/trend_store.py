"""Shared idempotent upsert for weekly ``topic_trends`` streams."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.tables import TopicTrendRow

STREAMS = frozenset({"gtrends_index", "yt_velocity_index", "wikimedia_views"})


def upsert_weekly(
    session: Session, topic_slug: str, stream: str, values: Mapping[date, float]
) -> int:
    """Write one stream, leaving the others intact; real data evicts simulated rows."""
    if stream not in STREAMS:
        raise ValueError(f"unknown stream: {stream}")
    if not values:
        return 0
    if any(week.weekday() != 0 for week in values):
        raise ValueError("week_start must be a Monday")
    session.execute(
        delete(TopicTrendRow).where(
            TopicTrendRow.topic_slug == topic_slug, TopicTrendRow.is_simulated
        )
    )
    stmt = insert(TopicTrendRow)
    session.execute(
        stmt.on_conflict_do_update(
            index_elements=["topic_slug", "geo_code", "week_start"],
            set_={stream: stmt.excluded[stream]},
        ),
        [
            {"topic_slug": topic_slug, "week_start": w, "geo_code": "IN", stream: float(v)}
            for w, v in sorted(values.items())
        ],
    )
    return len(values)
