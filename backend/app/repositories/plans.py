"""Campaign and immutable plan persistence."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.errors import AppError
from app.models.tables import (
    Campaign,
    CampaignSpecRow,
    OptimizationRun,
    PlanRevision,
    SelectedAllocation,
)
from app.schemas.campaign import CampaignDetail, CampaignResponse, CampaignSpec
from app.schemas.plan import PlanPatch, PlanResponse


async def save_campaign(session: AsyncSession, c: CampaignResponse) -> None:
    spec = c.campaign_spec
    session.add(
        Campaign(
            campaign_id=c.campaign_id,
            raw_brief=c.raw_brief,
            parser_source=c.parser_source,
            parser_latency_ms=c.parser_latency_ms,
            status=c.status,
        )
    )
    await session.flush()
    session.add(
        CampaignSpecRow(
            campaign_id=c.campaign_id,
            budget_inr=spec.budget_inr,
            duration_weeks=spec.campaign_duration_weeks,
            product_category=spec.product_category,
            objective_mode=spec.objective.mode,
            weight_reach=spec.objective.weight_reach,
            weight_engagement=spec.objective.weight_engagement,
            risk_lambda=spec.objective.risk_aversion_lambda,
            constraints_json=spec.constraints.model_dump(),
            target_audience_json=spec.target_audience.model_dump(),
            spec_json=spec.model_dump(),
            parse_meta_json=c.model_dump(
                include={"inferred_defaults", "follow_up_questions", "parser_notes"}
            ),
        )
    )
    await session.commit()


async def get_campaign(session: AsyncSession, campaign_id: str) -> CampaignDetail:
    row = await session.get(Campaign, campaign_id)
    spec = await session.get(CampaignSpecRow, campaign_id)
    if row is None or spec is None:
        raise AppError(404, "CAMPAIGN_NOT_FOUND", "No campaign with this id.")
    plans = await session.scalars(
        select(OptimizationRun.plan_id)
        .where(OptimizationRun.campaign_id == campaign_id)
        .order_by(OptimizationRun.created_at)
    )
    return CampaignDetail.model_validate(
        {
            "campaign_id": row.campaign_id,
            "parser_source": row.parser_source,
            "parser_latency_ms": row.parser_latency_ms,
            "status": row.status,
            "raw_brief": row.raw_brief,
            "campaign_spec": CampaignSpec.model_validate(spec.spec_json),
            "created_at": row.created_at,
            "plan_ids": list(plans.all()),
            **spec.parse_meta_json,
        }
    )


async def get_snapshot(session: AsyncSession, root_plan_id: str) -> dict[str, Any] | None:
    """The stored evidence for every creator considered: several megabytes on a real pool."""
    snapshot: dict[str, Any] | None = await session.scalar(
        select(OptimizationRun.evidence_snapshot_json).where(
            OptimizationRun.plan_id == root_plan_id
        )
    )
    return snapshot


async def get_run(session: AsyncSession, plan_id: str) -> OptimizationRun:
    """One plan without its evidence snapshot, which `get_snapshot` reads when needed."""
    run = await session.scalar(
        select(OptimizationRun)
        .where(OptimizationRun.plan_id == plan_id)
        .options(defer(OptimizationRun.evidence_snapshot_json, raiseload=True))
    )
    if run is None:
        raise AppError(404, "PLAN_NOT_FOUND", "No plan with this id.")
    if run.response_json is None:
        raise AppError(
            410,
            "EVIDENCE_EXPIRED",
            "Source data for this plan passed its 30-day retention limit. Generate a new plan.",
        )
    return run


async def save_plan(
    session: AsyncSession,
    plan: PlanResponse,
    *,
    root_plan_id: str,
    config: dict[str, Any],
    snapshot: dict[str, Any] | None,
    expires_at: Any,
    revision: tuple[str | None, PlanPatch] | None,
) -> None:
    """Add every row for one plan; the caller commits once, so a plan is all-or-nothing."""
    body = plan.model_dump(mode="json")
    session.add(
        OptimizationRun(
            plan_id=plan.plan_id,
            campaign_id=plan.campaign_id,
            parent_plan_id=plan.parent_plan_id,
            root_plan_id=root_plan_id,
            version_num=plan.version,
            status=plan.status,
            budget_inr=plan.summary.budget_inr,
            total_spend_inr=plan.summary.total_spend_inr,
            pricing_regime=plan.provenance_flags.pricing_regime,
            solver_time_ms=plan.solver_metadata.solve_time_ms,
            summary_json=body["summary"],
            exclusions_json=body["exclusions"],
            narrative_json=body["narrative"],
            config_json=config,
            response_json=body,
            evidence_snapshot_json=snapshot,
            evidence_expires_at=expires_at,
            created_at=plan.created_at,
        )
    )
    await session.flush()
    session.add_all(
        SelectedAllocation(
            plan_id=plan.plan_id,
            creator_id=a.creator_id,
            posts_allocated=a.posts_allocated,
            allocated_spend_inr=a.allocated_spend_inr,
            expected_views_med=a.predicted_views.median,
            expected_eng_med=a.predicted_engagement.median,
            trend_multiplier=a.trend_evidence.multiplier,
            deterministic_rationale=a.deterministic_rationale,
        )
        for a in plan.allocations
    )
    if revision and plan.parent_plan_id and plan.delta_vs_parent:
        prompt, patch = revision
        session.add(
            PlanRevision(
                parent_plan_id=plan.parent_plan_id,
                child_plan_id=plan.plan_id,
                user_instruction=prompt,
                patch_json=patch.model_dump(exclude_none=True),
                delta_json=plan.delta_vs_parent.model_dump(mode="json"),
            )
        )
