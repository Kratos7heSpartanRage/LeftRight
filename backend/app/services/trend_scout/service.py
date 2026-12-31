"""Trend Scout service: database history in, bounded topic forecasts out."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Sequence
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.evidence import load_trend_points, topics_for_category
from app.schemas.trend import TopicTrend
from app.services.trend_scout.forecaster import WeekPoint, cold_start, forecast_topic

_CACHE: OrderedDict[tuple[object, ...], TopicTrend] = OrderedDict()
_CACHE_SIZE = 512


def _forecast_many(
    history: dict[str, list[WeekPoint]], slugs: Sequence[str], as_of: date, horizon: int
) -> dict[str, TopicTrend]:
    out = {}
    for slug in slugs:
        points = history.get(slug, [])
        if not points:
            out[slug] = cold_start(slug)
            continue
        key = (slug, as_of, horizon, hash(tuple(points)))
        cached = _CACHE.get(key)
        if cached is None:
            cached = forecast_topic(slug, points, as_of, horizon)
            _CACHE[key] = cached
            while len(_CACHE) > _CACHE_SIZE:
                _CACHE.popitem(last=False)
        out[slug] = cached
    return out


async def forecast_slugs(
    session: AsyncSession, slugs: Sequence[str], as_of: date, horizon: int
) -> dict[str, TopicTrend]:
    unique = sorted(set(slugs))
    history = await load_trend_points(session, unique, as_of)
    return await asyncio.to_thread(_forecast_many, history, unique, as_of, horizon)


async def forecast_category(
    session: AsyncSession, category: str | None, as_of: date, horizon: int
) -> list[TopicTrend]:
    slugs = await topics_for_category(session, category)
    trends = await forecast_slugs(session, slugs, as_of, horizon)
    return sorted(trends.values(), key=lambda t: (-t.forecast_growth_pct, t.topic_slug))
