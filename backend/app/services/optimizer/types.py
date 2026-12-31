"""Solver inputs/outputs. Everything here is deterministic and LLM-free."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from pydantic import Field

from app.schemas.auditor import CreatorAudit
from app.schemas.campaign import CampaignSpec
from app.schemas.common import Contract, ObjectiveMode, Tier
from app.schemas.intel import CreatorPrediction
from app.schemas.trend import TopicTrend

DIMINISHING = (1.00, 0.72, 0.48)
RISING_THRESHOLD_PCT = 15.0
OBJECTIVE_WEIGHTS: dict[ObjectiveMode, tuple[float, float]] = {
    "max_reach": (0.85, 0.15),
    "max_engagement": (0.15, 0.85),
    "balanced": (0.50, 0.50),
    "trend_focused": (0.45, 0.55),
}


class Candidate(Contract):
    """One creator with evidence from all three agents plus simulated prices."""

    creator_id: str
    display_alias: str
    tier: Tier
    followers: int | None = None
    slot_costs: tuple[int, int, int]
    prediction: CreatorPrediction
    audit: CreatorAudit
    trend: TopicTrend
    is_simulated: bool = False

    @property
    def is_rising(self) -> bool:
        return (
            self.trend.direction == "rising"
            and self.trend.forecast_growth_pct >= RISING_THRESHOLD_PCT
        )

    @property
    def quality(self) -> float:
        return self.trend.multiplier * self.audit.brand_fit_score * self.audit.reliability_score

    def effective(self, risk_lambda: float) -> tuple[float, float]:
        p = self.prediction
        views = (1 - risk_lambda) * p.pred_views_med + risk_lambda * p.pred_views_low
        eng = (1 - risk_lambda) * p.pred_eng_med + risk_lambda * p.pred_eng_low
        return views * self.quality, eng * self.quality


class SolverConfig(Contract):
    budget_inr: int
    objective_mode: ObjectiveMode = "balanced"
    weight_reach: float = 0.5
    weight_engagement: float = 0.5
    risk_lambda: float = 0.35
    min_brand_fit: float = 0.70
    min_reliability: float = 0.75
    avoid_high_anomaly: bool = True
    max_share: float = 0.35
    min_creators: int = 4
    max_creators: int = 10
    max_posts: int = 3
    rising_floor: float = 0.60
    force_include: frozenset[str] = Field(default_factory=frozenset)
    force_exclude: frozenset[str] = Field(default_factory=frozenset)
    override_guardrails: bool = False
    # Defaults the manager never asked for may be relaxed (and disclosed) instead of failing.
    min_creators_is_default: bool = False
    rising_floor_is_default: bool = False

    def updated(self, **changes: Any) -> SolverConfig:
        return SolverConfig.model_validate({**self.model_dump(), **changes})

    @classmethod
    def from_spec(cls, spec: CampaignSpec, default_fields: set[str]) -> SolverConfig:
        if spec.budget_inr is None:
            raise ValueError("budget is required before optimizing")
        c, o = spec.constraints, spec.objective
        return cls(
            budget_inr=spec.budget_inr,
            objective_mode=o.mode,
            weight_reach=o.weight_reach,
            weight_engagement=o.weight_engagement,
            risk_lambda=o.risk_aversion_lambda,
            min_brand_fit=c.min_brand_fit,
            min_reliability=c.min_reliability,
            avoid_high_anomaly=c.avoid_high_anomaly,
            max_share=c.max_single_creator_budget_share,
            min_creators=c.min_creators,
            max_creators=c.max_creators,
            max_posts=c.max_posts_per_creator,
            rising_floor=c.min_rising_topic_budget_share,
            force_include=frozenset(c.force_include_creator_ids),
            force_exclude=frozenset(c.force_exclude_creator_ids),
            min_creators_is_default="constraints.min_creators" in default_fields,
            rising_floor_is_default="constraints.min_rising_topic_budget_share" in default_fields,
        )


def default_min_creators(budget_inr: int) -> int:
    if budget_inr >= 800_000:
        return 4
    if budget_inr >= 300_000:
        return 3
    return 2 if budget_inr >= 100_000 else 1


@dataclass(frozen=True)
class Solution:
    posts: dict[str, int]
    spend_inr: int
    utopia_views: float
    utopia_eng: float
    achieved_views: float
    achieved_eng: float
    objective: float
    mip_gap: float
    solve_time_ms: float
    relaxed_defaults: tuple[str, ...] = field(default=())

    def with_relaxed(self, *names: str) -> Solution:
        return replace(self, relaxed_defaults=(*self.relaxed_defaults, *names))


class InfeasibleError(Exception):
    """No plan satisfies every active constraint."""
