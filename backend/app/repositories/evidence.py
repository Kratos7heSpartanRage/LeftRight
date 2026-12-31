"""Creators, trends, cached predictions and cached audits."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tables import (
    AuditAssessmentRow,
    Creator,
    HistoricalPost,
    ModelVersion,
    PredictionRecord,
    TopicCatalog,
    TopicTrendRow,
)
from app.schemas.auditor import CreatorAudit
from app.schemas.intel import CreatorPrediction
from app.services.trend_scout.forecaster import WeekPoint


async def active_creators(session: AsyncSession, *, simulated: bool) -> list[Creator]:
    """Creators usable now: expired YouTube rows are never served, even before the purge runs."""
    stmt = (
        select(Creator)
        .where(
            Creator.is_active,
            Creator.is_simulated == simulated,
            or_(Creator.expires_at.is_(None), Creator.expires_at > func.now()),
        )
        .order_by(Creator.creator_id)
    )
    return list((await session.scalars(stmt)).all())


async def topics_for_category(session: AsyncSession, category: str | None) -> list[str]:
    stmt = select(TopicCatalog.topic_slug).order_by(TopicCatalog.topic_slug)
    if category:
        stmt = stmt.where(TopicCatalog.category == category)
    return list((await session.scalars(stmt)).all())


async def load_trend_points(
    session: AsyncSession, slugs: Sequence[str], as_of: date
) -> dict[str, list[WeekPoint]]:
    t = TopicTrendRow
    stmt = (
        select(
            t.topic_slug,
            t.week_start,
            t.gtrends_index,
            t.yt_velocity_index,
            t.wikimedia_views,
            t.is_simulated,
        )
        .where(t.topic_slug.in_(slugs), t.week_start <= as_of, t.geo_code == "IN")
        .order_by(t.topic_slug, t.week_start)
    )
    out: dict[str, list[WeekPoint]] = defaultdict(list)
    for slug, week, gt, yt, wiki, sim in (await session.execute(stmt)).all():
        out[slug].append(WeekPoint(week, gt, yt, wiki, sim))
    return out


async def _ensure_model(session: AsyncSession, version: str, agent: str) -> None:
    stmt = insert(ModelVersion).values(model_version=version, agent_type=agent)
    await session.execute(stmt.on_conflict_do_nothing())


async def save_predictions(session: AsyncSession, rows: Sequence[CreatorPrediction]) -> None:
    for version in {r.model_version for r in rows}:
        await _ensure_model(session, version, "influencer_intel")
    if rows:
        values = [r.model_dump(exclude={"top_feature_drivers"}) for r in rows]
        await session.execute(insert(PredictionRecord), values)


async def cached_predictions(session: AsyncSession, ids: Sequence[str]) -> list[CreatorPrediction]:
    p = PredictionRecord
    stmt = (
        select(p)
        .where(p.creator_id.in_(ids))
        .distinct(p.creator_id)
        .order_by(p.creator_id, p.feature_cutoff_at.desc(), p.prediction_id.desc())
    )
    fields = CreatorPrediction.model_fields.keys() - {"top_feature_drivers"}
    return [
        CreatorPrediction(**{f: getattr(row, f) for f in fields})
        for row in (await session.scalars(stmt)).all()
    ]


async def save_audits(
    session: AsyncSession, campaign_id: str, version: str, rows: Sequence[CreatorAudit]
) -> None:
    await _ensure_model(session, version, "campaign_auditor")
    extra = {"anomaly_indicators", "evidence", "confidence", "limitations"}
    values = [
        {
            "campaign_id": campaign_id,
            "creator_id": r.creator_id,
            "model_version": version,
            "reliability_score": r.reliability_score,
            "brand_fit_score": r.brand_fit_score,
            "anomaly_severity": r.anomaly_severity,
            "safety_pass": r.safety_pass,
            "evidence_json": r.model_dump(include=extra),
            "warnings_json": r.warnings,
        }
        for r in rows
    ]
    if values:
        await session.execute(insert(AuditAssessmentRow), values)


async def cached_audits(
    session: AsyncSession, campaign_id: str, ids: Sequence[str]
) -> list[CreatorAudit]:
    """Only this campaign's audits: brand fit does not transfer between briefs."""
    a = AuditAssessmentRow
    stmt = (
        select(a)
        .where(a.campaign_id == campaign_id, a.creator_id.in_(ids))
        .distinct(a.creator_id)
        .order_by(a.creator_id, a.audit_id.desc())
    )
    return [
        CreatorAudit(
            creator_id=r.creator_id,
            reliability_score=r.reliability_score,
            anomaly_severity=r.anomaly_severity,
            brand_fit_score=r.brand_fit_score,
            safety_pass=r.safety_pass,
            warnings=r.warnings_json,
            **r.evidence_json,
        )
        for r in (await session.scalars(stmt)).all()
    ]


async def view_dispersion(
    session: AsyncSession, ids: Sequence[str]
) -> dict[str, tuple[int, float]]:
    """``creator_id -> (posts, coefficient of variation of views)`` for the audit heuristic."""
    p = HistoricalPost
    stmt = (
        select(
            p.creator_id,
            func.count(),
            func.stddev_pop(p.views_count) / func.nullif(func.avg(p.views_count), 0),
        )
        .where(p.creator_id.in_(ids), p.published_at <= datetime.now(UTC))
        .group_by(p.creator_id)
    )
    return {cid: (n, float(cv or 0)) for cid, n, cv in (await session.execute(stmt)).all()}
