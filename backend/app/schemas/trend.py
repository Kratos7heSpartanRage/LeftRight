"""Operation 3: Trend Scout."""

from __future__ import annotations

from datetime import date

from pydantic import Field

from app.schemas.common import Contract, Direction


class TopicTrend(Contract):
    topic_slug: str
    direction: Direction
    forecast_growth_pct: float
    pi80_low: float | None
    pi80_high: float | None
    confidence: float = Field(ge=0.15, le=0.95)
    multiplier: float = Field(ge=0.75, le=1.35)
    method: str
    weeks_used: int
    last_observed_week: date | None
    sources: list[str]
    is_simulated: bool = False
    is_stale: bool = False
    error_code: str | None = None


class TrendsResponse(Contract):
    category: str | None
    horizon_weeks: int
    as_of: date
    trends: list[TopicTrend]
    attribution: str = (
        "Data sources: Google Trends (geo=IN); Wikimedia Pageviews (CC0); YouTube topic velocity."
    )
