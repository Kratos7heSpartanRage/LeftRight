"""Operations 6-9: plans, explanations and revisions."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.schemas.auditor import AnomalyIndicator
from app.schemas.campaign import MAX_BUDGET_INR, MIN_BUDGET_INR
from app.schemas.common import (
    Contract,
    CreatorId,
    Direction,
    Interval,
    ObjectiveMode,
    PricingRegime,
    Severity,
    Tier,
    Unit,
)


class PlanPatch(Contract):
    """Partial change; omitted fields keep the parent's value."""

    budget_inr: int | None = Field(default=None, ge=MIN_BUDGET_INR, le=MAX_BUDGET_INR)
    min_creators: int | None = Field(default=None, ge=1, le=50)
    max_creators: int | None = Field(default=None, ge=1, le=50)
    objective_mode: ObjectiveMode | None = None
    min_brand_fit: Unit | None = None
    min_reliability: Unit | None = None
    max_single_creator_budget_share: float | None = Field(default=None, gt=0, le=1)
    min_rising_topic_budget_share: Unit | None = None
    force_include_creator_ids: list[CreatorId] = Field(default_factory=list, max_length=50)
    force_exclude_creator_ids: list[CreatorId] = Field(default_factory=list, max_length=500)
    override_guardrails: bool = False


class GeneratePlanRequest(Contract):
    override_constraints: PlanPatch | None = None
    include_narrative: bool = True
    pricing_regime: PricingRegime = "india_2026_midmarket"


class RevisePlanRequest(Contract):
    revision_prompt: str | None = Field(default=None, max_length=1000)
    patch: PlanPatch = Field(default_factory=PlanPatch)
    include_narrative: bool = True


class SolverMetadata(Contract):
    solver: str = "scipy_highs"
    solve_time_ms: float
    mip_gap: float
    utopia_views_eff: float
    utopia_eng_eff: float
    pareto_reach_pct: float
    pareto_engagement_pct: float


class ProvenanceFlags(Contract):
    predictions_source: str
    auditor_source: str
    trends_simulated: bool
    creators_are_simulated: bool
    pricing_is_simulated: Literal[True] = True
    pricing_regime: PricingRegime
    degraded_agents: list[str] = Field(default_factory=list)
    relaxed_defaults: list[str] = Field(default_factory=list)


class PlanSummary(Contract):
    budget_inr: int
    total_spend_inr: int
    unspent_inr: int
    budget_utilization_pct: float
    creators_selected: int
    total_posts: int
    expected_views: Interval
    expected_engagement: Interval
    estimated_cpm_inr: float | None
    estimated_cpe_inr: float | None


class TrendEvidence(Contract):
    topic_slug: str
    direction: Direction
    forecast_growth_pct: float
    confidence: float
    multiplier: float


class AuditEvidence(Contract):
    brand_fit: Unit
    reliability: Unit
    anomaly_severity: Severity
    safety_pass: bool = True
    anomaly_indicators: list[AnomalyIndicator] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SlotEvidence(Contract):
    slot: int
    cost_inr: int
    marginal_utility_per_lakh: float
    purchased: bool
    reason: str


class Allocation(Contract):
    creator_id: str
    display_alias: str
    tier: Tier
    posts_allocated: int = Field(ge=1, le=3)
    allocated_spend_inr: int
    budget_share_pct: float
    predicted_views: Interval
    predicted_engagement: Interval
    trend_evidence: TrendEvidence
    audit_evidence: AuditEvidence
    slot_evidence: list[SlotEvidence]
    feature_drivers: list[str] = Field(default_factory=list)
    guardrail_overridden: bool = False
    cold_start: bool = False
    deterministic_rationale: str


class Exclusion(Contract):
    creator_id: str
    display_alias: str
    tier: Tier
    exclusion_type: Literal["guardrail", "economic_tradeoff", "manager_override"]
    reason_codes: list[str]
    detail: str
    agent_disagreement: bool = False
    supported_by: list[Literal["trend_scout", "influencer_intel"]] = Field(
        default_factory=list, description="Agents in favour of a creator the Auditor held back."
    )
    trend_evidence: TrendEvidence
    audit_evidence: AuditEvidence


class Narrative(Contract):
    narrator_model: str
    grounding_verified: bool
    executive_summary: str
    fallback_reason: str | None = None


class PlanDelta(Contract):
    spend_delta_inr: int
    views_median_delta: float
    eng_median_delta: float
    creators_added: list[str]
    creators_dropped: list[str]
    post_count_changes: dict[str, tuple[int, int]]


class PlanLimits(Contract):
    """The limits this version was solved under, after every change so far."""

    min_brand_fit: Unit
    min_reliability: Unit
    min_creators: int
    max_creators: int


class PlanResponse(Contract):
    plan_id: str
    campaign_id: str
    version: int
    parent_plan_id: str | None
    status: Literal["optimal"]
    created_at: datetime
    objective_mode: ObjectiveMode | None = None
    changes: PlanPatch | None = Field(
        default=None, description="What this version changed, as understood from the request."
    )
    limits: PlanLimits | None = Field(default=None, description="Absent on older stored plans.")
    solver_metadata: SolverMetadata
    provenance_flags: ProvenanceFlags
    summary: PlanSummary
    allocations: list[Allocation]
    exclusions: list[Exclusion]
    narrative: Narrative | None = None
    delta_vs_parent: PlanDelta | None = None


class Counterfactual(Contract):
    feasible: bool
    required_spend_inr: int | None = None
    displaced_creators: list[str] = Field(default_factory=list)
    added_creators: list[str] = Field(default_factory=list)
    post_reductions: dict[str, dict[str, int]] = Field(default_factory=dict)
    median_views_delta: float | None = None
    median_engagement_delta: float | None = None
    new_cpm_inr: float | None = None
    new_cpe_inr: float | None = None
    requires_guardrail_override: bool = False
    summary: str


class ExplainResponse(Contract):
    plan_id: str
    creator_id: str
    selected: bool
    exclusion_type: str | None = None
    allocation: Allocation | None = None
    exclusion: Exclusion | None = None
    counterfactual_if_forced: Counterfactual | None = None
    counterfactual_if_removed: Counterfactual | None = None


class BudgetPoint(Contract):
    """The best plan at one budget, re-solved on the same evidence."""

    budget_inr: int
    feasible: bool
    total_spend_inr: int | None = None
    creators_selected: int | None = None
    total_posts: int | None = None
    expected_views: Interval | None = None
    expected_engagement: Interval | None = None


class BudgetCurveResponse(Contract):
    plan_id: str
    points: list[BudgetPoint]
    disclaimer: str


class RecoveryPatch(Contract):
    """A verified-feasible change the UI can submit as-is."""

    label: str
    patch: dict[str, Any]
