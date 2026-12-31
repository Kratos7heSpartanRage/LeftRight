"""SQLAlchemy ORM for the 13 tables in docs/DATABASE_SCHEMA.md."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    MetaData,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "idx_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        str: Text,
        int: BigInteger,
        datetime: TIMESTAMP(timezone=True),
        dict[str, Any]: JSONB(none_as_null=True),
        list[Any]: JSONB(none_as_null=True),
    }


class TopicCatalog(Base):
    __tablename__ = "topic_catalog"
    topic_slug: Mapped[str] = mapped_column(primary_key=True)
    display_name: Mapped[str]
    category: Mapped[str] = mapped_column(index=True)
    wikimedia_article: Mapped[str | None]
    keywords_json: Mapped[list[Any]] = mapped_column(server_default=text("'[]'::jsonb"))


class Creator(Base):
    __tablename__ = "creators"
    __table_args__ = (
        CheckConstraint(
            "tier IN ('nano','micro','mid_tier','macro','mega','unknown')", name="tier"
        ),
    )
    creator_id: Mapped[str] = mapped_column(primary_key=True)
    platform: Mapped[str]
    external_id_hash: Mapped[str] = mapped_column(unique=True)
    display_alias: Mapped[str]
    primary_topic_slug: Mapped[str] = mapped_column(ForeignKey("topic_catalog.topic_slug"))
    tier: Mapped[str]
    latest_followers: Mapped[int | None]
    median_recent_views: Mapped[float | None]
    country_code: Mapped[str]
    is_simulated: Mapped[bool] = mapped_column(server_default=text("false"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    fetched_at: Mapped[datetime | None]
    expires_at: Mapped[datetime | None] = mapped_column(index=True)


class HistoricalPost(Base):
    __tablename__ = "historical_posts"
    post_id: Mapped[str] = mapped_column(primary_key=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("creators.creator_id", ondelete="CASCADE"))
    published_at: Mapped[datetime]
    content_format: Mapped[str]
    topic_slug: Mapped[str]
    views_count: Mapped[int]
    likes_count: Mapped[int]
    comments_count: Mapped[int]
    followers_at_publish: Mapped[int | None]
    is_sponsored_proxy: Mapped[bool | None]
    ingested_at: Mapped[datetime] = mapped_column(server_default=func.now())


Index("idx_posts_creator_published", HistoricalPost.creator_id, HistoricalPost.published_at.desc())


class TopicTrendRow(Base):
    __tablename__ = "topic_trends"
    __table_args__ = (
        Index("idx_trends_slug_geo_week", "topic_slug", "geo_code", "week_start", unique=True),
        CheckConstraint(
            "trend_multiplier IS NULL OR trend_multiplier BETWEEN 0.75 AND 1.35", name="multiplier"
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    topic_slug: Mapped[str] = mapped_column(ForeignKey("topic_catalog.topic_slug"))
    week_start: Mapped[date]
    geo_code: Mapped[str] = mapped_column(server_default="IN")
    composite_index: Mapped[float | None]
    wikimedia_views: Mapped[float | None]
    gtrends_index: Mapped[float | None]
    yt_velocity_index: Mapped[float | None]
    forecast_growth_4w: Mapped[float | None]
    pi80_low: Mapped[float | None]
    pi80_high: Mapped[float | None]
    confidence_score: Mapped[float | None]
    trend_multiplier: Mapped[float | None]
    direction: Mapped[str | None]
    is_simulated: Mapped[bool] = mapped_column(server_default=text("false"))


class Campaign(Base):
    __tablename__ = "campaigns"
    campaign_id: Mapped[str] = mapped_column(primary_key=True)
    raw_brief: Mapped[str]
    parser_source: Mapped[str]
    parser_latency_ms: Mapped[int]
    status: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CampaignSpecRow(Base):
    __tablename__ = "campaign_specs"
    __table_args__ = (
        CheckConstraint("budget_inr BETWEEN 50000 AND 50000000", name="budget_range"),
    )
    campaign_id: Mapped[str] = mapped_column(
        ForeignKey("campaigns.campaign_id", ondelete="CASCADE"), primary_key=True
    )
    budget_inr: Mapped[int | None]  # NULL while a clarification is outstanding.
    duration_weeks: Mapped[int]
    product_category: Mapped[str | None]
    objective_mode: Mapped[str]
    weight_reach: Mapped[float]
    weight_engagement: Mapped[float]
    risk_lambda: Mapped[float]
    constraints_json: Mapped[dict[str, Any]]
    target_audience_json: Mapped[dict[str, Any]]
    spec_json: Mapped[dict[str, Any]]
    parse_meta_json: Mapped[dict[str, Any]]


class ModelVersion(Base):
    __tablename__ = "model_versions"
    model_version: Mapped[str] = mapped_column(primary_key=True)
    agent_type: Mapped[str]
    git_sha: Mapped[str | None]
    training_metrics_json: Mapped[dict[str, Any] | None]
    trained_at: Mapped[datetime | None]


class PredictionRecord(Base):
    __tablename__ = "prediction_records"
    __table_args__ = (
        CheckConstraint(
            "pred_views_low <= pred_views_med AND pred_views_med <= pred_views_high",
            name="views_order",
        ),
        CheckConstraint(
            "pred_eng_low <= pred_eng_med AND pred_eng_med <= pred_eng_high", name="eng_order"
        ),
    )
    prediction_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("creators.creator_id", ondelete="CASCADE"))
    model_version: Mapped[str] = mapped_column(ForeignKey("model_versions.model_version"))
    feature_cutoff_at: Mapped[datetime]
    pred_views_low: Mapped[float]
    pred_views_med: Mapped[float]
    pred_views_high: Mapped[float]
    pred_eng_low: Mapped[float]
    pred_eng_med: Mapped[float]
    pred_eng_high: Mapped[float]
    uncertainty_score: Mapped[float]
    sample_posts_used: Mapped[int | None]


Index(
    "idx_predictions_creator_cutoff",
    PredictionRecord.creator_id,
    PredictionRecord.feature_cutoff_at.desc(),
)


class AuditAssessmentRow(Base):
    __tablename__ = "audit_assessments"
    __table_args__ = (
        CheckConstraint(
            "reliability_score BETWEEN 0.0 AND 1.0 AND brand_fit_score BETWEEN 0.0 AND 1.0",
            name="unit_scores",
        ),
        Index("idx_audits_campaign_creator", "campaign_id", "creator_id"),
    )
    audit_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    campaign_id: Mapped[str] = mapped_column(
        ForeignKey("campaigns.campaign_id", ondelete="CASCADE")
    )
    creator_id: Mapped[str] = mapped_column(ForeignKey("creators.creator_id", ondelete="CASCADE"))
    model_version: Mapped[str] = mapped_column(ForeignKey("model_versions.model_version"))
    reliability_score: Mapped[float]
    brand_fit_score: Mapped[float]
    anomaly_severity: Mapped[str]
    safety_pass: Mapped[bool]
    evidence_json: Mapped[dict[str, Any]]
    warnings_json: Mapped[list[Any]]
    assessed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OptimizationRun(Base):
    __tablename__ = "optimization_runs"
    __table_args__ = (
        CheckConstraint("total_spend_inr <= budget_inr", name="within_budget"),
        Index("idx_runs_campaign", "campaign_id"),
    )
    plan_id: Mapped[str] = mapped_column(primary_key=True)
    campaign_id: Mapped[str] = mapped_column(
        ForeignKey("campaigns.campaign_id", ondelete="CASCADE")
    )
    parent_plan_id: Mapped[str | None] = mapped_column(ForeignKey("optimization_runs.plan_id"))
    # Evidence is stored once on the root plan and shared by every revision.
    root_plan_id: Mapped[str]
    version_num: Mapped[int]
    status: Mapped[str]
    budget_inr: Mapped[int]
    total_spend_inr: Mapped[int]
    pricing_regime: Mapped[str]
    solver_time_ms: Mapped[float]
    summary_json: Mapped[dict[str, Any]]
    exclusions_json: Mapped[list[Any]]
    narrative_json: Mapped[dict[str, Any] | None]
    config_json: Mapped[dict[str, Any]]
    response_json: Mapped[dict[str, Any] | None]
    evidence_snapshot_json: Mapped[dict[str, Any] | None]
    evidence_expires_at: Mapped[datetime | None] = mapped_column(index=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SelectedAllocation(Base):
    __tablename__ = "selected_allocations"
    __table_args__ = (
        CheckConstraint("posts_allocated BETWEEN 1 AND 5", name="posts"),
        Index("idx_allocations_plan", "plan_id"),
    )
    allocation_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    plan_id: Mapped[str] = mapped_column(
        ForeignKey("optimization_runs.plan_id", ondelete="CASCADE")
    )
    creator_id: Mapped[str] = mapped_column(ForeignKey("creators.creator_id", ondelete="CASCADE"))
    posts_allocated: Mapped[int]
    allocated_spend_inr: Mapped[int]
    expected_views_med: Mapped[float]
    expected_eng_med: Mapped[float]
    trend_multiplier: Mapped[float]
    deterministic_rationale: Mapped[str]


class PlanRevision(Base):
    __tablename__ = "plan_revisions"
    __table_args__ = (UniqueConstraint("child_plan_id"),)
    revision_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    parent_plan_id: Mapped[str] = mapped_column(
        ForeignKey("optimization_runs.plan_id", ondelete="CASCADE")
    )
    child_plan_id: Mapped[str] = mapped_column(
        ForeignKey("optimization_runs.plan_id", ondelete="CASCADE")
    )
    user_instruction: Mapped[str | None]
    patch_json: Mapped[dict[str, Any]]
    delta_json: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"
    eval_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    eval_type: Mapped[str]
    dataset_name: Mapped[str]
    cutoff_date: Mapped[date | None]
    budget_inr: Mapped[int]
    pricing_regime: Mapped[str]
    milp_metrics_json: Mapped[dict[str, Any]]
    baseline_metrics_json: Mapped[dict[str, Any]]
    lift_ci_json: Mapped[dict[str, Any] | None]
    run_at: Mapped[datetime] = mapped_column(server_default=func.now())
