"""Pydantic v2 DTOs matching Contract B (docs/API_CONTRACTS.md §4)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

AnomalySeverity = Literal["low", "medium", "high"]


class AnomalyIndicator(BaseModel):
    """Structured peer-tier deviation for one engagement/dispersion metric."""

    metric: str
    observed: float
    tier_median: float
    z_score: float


class CreatorAuditInput(BaseModel):
    """Pre-aggregated, pseudonymized creator input for Campaign Auditor.

    Note: Zero raw handles or platform channel IDs are permitted here.
    """

    creator_id: str = Field(..., min_length=1, description="Pseudonymous ID (e.g., cr_in_005)")
    tier: Literal["nano", "micro", "mid_tier", "macro", "mega"] = "micro"
    display_alias: str | None = None
    primary_topic_slug: str | None = None
    sample_text: str = Field(
        default="",
        description=(
            "Concatenated recent post titles/descriptions/bio for brand-fit & safety checks"
        ),
    )
    embedding: list[float] | None = Field(
        default=None,
        description="Optional pre-computed MiniLM content embedding stored offline",
    )
    sample_posts_used: int = Field(default=0, ge=0)

    # Strictly causal statistical ratios (derived from public post metrics)
    engagement_per_view: float = Field(..., ge=0.0)
    comment_to_like_ratio: float = Field(..., ge=0.0)
    view_spike_cv: float = Field(..., ge=0.0)
    views_to_followers_ratio: float | None = Field(
        default=None,
        ge=0.0,
        description="NULL when historical followers_at_publish is unavailable (e.g. live YT API)",
    )


class AuditAssessment(BaseModel):
    """Contract B per-creator assessment consumed by the HiGHS MILP optimizer."""

    creator_id: str
    reliability_score: float = Field(..., ge=0.0, le=1.0)
    anomaly_severity: AnomalySeverity
    brand_fit_score: float = Field(..., ge=0.0, le=1.0)
    safety_pass: bool
    anomaly_indicators: list[AnomalyIndicator] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    limitations: str = Field(
        default=(
            "Derived solely from public post counts; does not constitute proof of "
            "inauthentic activity."
        )
    )

    @field_validator("reliability_score", "brand_fit_score", "confidence")
    @classmethod
    def _reject_nan_or_inf(cls, value: float) -> float:
        import math

        if not math.isfinite(value):
            raise ValueError("Score must be finite.")
        return round(float(value), 4)


class AuditorResponse(BaseModel):
    """Top-level response matching POST /api/v1/agents/auditor/assess."""

    auditor_version: str
    assessments: list[AuditAssessment]
