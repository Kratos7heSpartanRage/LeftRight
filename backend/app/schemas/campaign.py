"""Operations 1-2: campaign parsing."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from app.schemas.common import Contract, CreatorId, ObjectiveMode, Unit

ProductCategory = Literal[
    "beauty_skincare",
    "campus_lifestyle",
    "fitness_wellness",
    "mens_grooming",
    "comedy_entertainment",
    "tech_gadgets",
    "food_beverage",
    "fashion_apparel",
    "home_interior",
    "travel_tourism",
    "personal_finance",
    "parenting_family",
    "other",
]
MIN_BUDGET_INR = 50_000
MAX_BUDGET_INR = 50_000_000


class TargetAudience(Contract):
    age_band: str = "18-34"
    persona: str = "general_consumers"
    geo_country: str = "IN"
    geo_tiers: list[str] = Field(default_factory=lambda: ["metro", "tier_1", "tier_2"])


class Objective(Contract):
    mode: ObjectiveMode = "balanced"
    weight_reach: Unit = 0.50
    weight_engagement: Unit = 0.50
    risk_aversion_lambda: Unit = 0.35


class Constraints(Contract):
    min_brand_fit: Unit = 0.70
    min_reliability: Unit = 0.75
    avoid_high_anomaly: bool = True
    max_single_creator_budget_share: float = Field(default=0.35, gt=0.0, le=1.0)
    min_creators: int = Field(default=4, ge=1, le=50)
    max_creators: int = Field(default=10, ge=1, le=50)
    max_posts_per_creator: int = Field(default=3, ge=1, le=3)
    min_rising_topic_budget_share: Unit = 0.60
    force_include_creator_ids: list[CreatorId] = Field(default_factory=list, max_length=50)
    force_exclude_creator_ids: list[CreatorId] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def _consistent(self) -> Constraints:
        if self.min_creators > self.max_creators:
            raise ValueError("min_creators cannot exceed max_creators")
        if set(self.force_include_creator_ids) & set(self.force_exclude_creator_ids):
            raise ValueError("a creator cannot be both force-included and force-excluded")
        return self


class CampaignSpec(Contract):
    brand_positioning: str = "mass_market"
    product_category: ProductCategory | None = None
    product_keywords: list[str] = Field(default_factory=list, max_length=20)
    target_audience: TargetAudience = Field(default_factory=TargetAudience)
    budget_inr: int | None = Field(default=None, ge=MIN_BUDGET_INR, le=MAX_BUDGET_INR)
    campaign_duration_weeks: int = Field(default=4, ge=1, le=12)
    platforms: list[Literal["youtube"]] = Field(default=["youtube"])
    objective: Objective = Field(default_factory=Objective)
    constraints: Constraints = Field(default_factory=Constraints)


class Clarifications(Contract):
    """Manager answers to follow-up questions; these always win over parsed values."""

    budget_inr: int | None = Field(default=None, ge=MIN_BUDGET_INR, le=MAX_BUDGET_INR)
    product_category: ProductCategory | None = None


class ParseRequest(Contract):
    brief: str = Field(min_length=1, max_length=2000)
    clarifications: Clarifications | None = None


class InferredDefault(Contract):
    field: str
    value: Any
    reason: str


class FollowUpQuestion(Contract):
    field: Literal["budget_inr", "product_category"]
    question: str
    options: list[int | str]


class CampaignResponse(Contract):
    campaign_id: str
    parser_source: str
    parser_latency_ms: int
    status: Literal["ready_to_optimize", "needs_clarification"]
    raw_brief: str
    campaign_spec: CampaignSpec
    inferred_defaults: list[InferredDefault]
    follow_up_questions: list[FollowUpQuestion] = Field(max_length=2)
    parser_notes: list[str] = Field(default_factory=list)


class CampaignDetail(CampaignResponse):
    created_at: datetime
    plan_ids: list[str]
