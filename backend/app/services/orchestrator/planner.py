"""Campaign orchestrator: evidence fan-out, solve, explain, persist, revise."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, cast

import structlog
from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.gateway import AgentGateway
from app.adapters.narrator import GroundedNarrator
from app.adapters.ports import AgentUnavailableError
from app.core.config import Settings
from app.core.errors import AppError
from app.core.ids import new_id
from app.models.tables import Creator, EvaluationResult, OptimizationRun
from app.repositories import evidence as evidence_repo
from app.repositories import plans as plan_repo
from app.schemas.auditor import CreatorAudit
from app.schemas.campaign import MAX_BUDGET_INR, MIN_BUDGET_INR, CampaignSpec
from app.schemas.common import PricingRegime
from app.schemas.evaluation import BaselineCompareResponse
from app.schemas.intel import CreatorPrediction
from app.schemas.plan import (
    BudgetCurveResponse,
    BudgetPoint,
    ExplainResponse,
    GeneratePlanRequest,
    Narrative,
    PlanLimits,
    PlanPatch,
    PlanResponse,
    ProvenanceFlags,
    RevisePlanRequest,
    SolverMetadata,
)
from app.schemas.trend import TopicTrend
from app.services.evaluation.baseline import top_followed
from app.services.goal_parser.revision import merge_patches, parse_revision
from app.services.optimizer.evidence import (
    build_allocations,
    build_exclusions,
    counterfactual,
    plan_delta,
    summarize,
)
from app.services.optimizer.relaxation import elastic_slacks, pruned_counts, recovery_patches
from app.services.optimizer.solver import SOLVER_THREADS, guardrail_codes, is_eligible, solve
from app.services.optimizer.types import (
    OBJECTIVE_WEIGHTS,
    Candidate,
    InfeasibleError,
    Solution,
    SolverConfig,
    default_min_creators,
)
from app.services.pricing.rate_card import first_post_price, slot_costs
from app.services.trend_scout.service import forecast_slugs
from app.services.trend_scout.topics import TOPIC_BY_SLUG

log = structlog.get_logger()
_CANDIDATES = TypeAdapter(list[Candidate])
DISCLAIMER = (
    "Predicted medians under simulated prices; an organic-post estimate, "
    "not causal advertising ROI."
)


Emit = Callable[[str, dict[str, Any]], None]
CURVE_MULTIPLES = (0.2, 0.35, 0.5, 0.65, 0.8, 1.0, 1.25, 1.5, 1.75, 2.0)
_CURVES: OrderedDict[str, BudgetCurveResponse] = OrderedDict()  # Plans never change once saved.


@dataclass(frozen=True)
class Evidence:
    candidates: list[Candidate]
    provenance: dict[str, Any]


# Reading back every creator takes far longer than answering a question about them, and people
# ask several questions about one plan. Evidence never changes once its plan is saved.
_EVIDENCE: OrderedDict[str, Evidence] = OrderedDict()
_EVIDENCE_KEPT = 8


def _remember(root_plan_id: str, evidence: Evidence) -> Evidence:
    _EVIDENCE[root_plan_id] = evidence
    _EVIDENCE.move_to_end(root_plan_id)
    while len(_EVIDENCE) > _EVIDENCE_KEPT:
        _EVIDENCE.popitem(last=False)
    return evidence


def _silent(stage: str, facts: dict[str, Any]) -> None:
    """Default progress listener."""


def budget_curve(candidates: Sequence[Candidate], cfg: SolverConfig) -> list[BudgetPoint]:
    """Solve the same campaign at a spread of budgets around the current one."""
    by_id = {c.creator_id: c for c in candidates}
    budgets = {
        min(max(round(cfg.budget_inr * m / 10_000) * 10_000, MIN_BUDGET_INR), MAX_BUDGET_INR)
        for m in CURVE_MULTIPLES
        if m != 1.0
    }

    def point(budget: int) -> BudgetPoint:
        # The plan's own budget keeps its exact configuration, so the curve passes through it.
        same = budget == cfg.budget_inr
        try:
            sol = solve(candidates, cfg if same else apply_patch(cfg, PlanPatch(budget_inr=budget)))
        except InfeasibleError:
            return BudgetPoint(budget_inr=budget, feasible=False)
        s = summarize(by_id, sol.posts, budget)
        return BudgetPoint(
            budget_inr=budget,
            feasible=True,
            total_spend_inr=s.total_spend_inr,
            creators_selected=s.creators_selected,
            total_posts=s.total_posts,
            expected_views=s.expected_views,
            expected_engagement=s.expected_engagement,
        )

    with ThreadPoolExecutor(SOLVER_THREADS) as threads:
        return list(threads.map(point, sorted(budgets | {cfg.budget_inr})))


def apply_patch(cfg: SolverConfig, patch: PlanPatch) -> SolverConfig:
    """Return the child configuration; explicit choices stop being relaxable defaults."""
    changes: dict[str, Any] = {}
    direct = {
        "budget_inr": "budget_inr",
        "max_creators": "max_creators",
        "min_brand_fit": "min_brand_fit",
        "min_reliability": "min_reliability",
        "max_single_creator_budget_share": "max_share",
    }
    for source, target in direct.items():
        value = getattr(patch, source)
        if value is not None:
            changes[target] = value
    if patch.min_creators is not None:
        changes |= {"min_creators": patch.min_creators, "min_creators_is_default": False}
    elif patch.budget_inr is not None and cfg.min_creators_is_default:
        changes["min_creators"] = default_min_creators(patch.budget_inr)
    # The limit just asked for wins over an older one that contradicts it.
    low = changes.get("min_creators", cfg.min_creators)
    high = changes.get("max_creators", cfg.max_creators)
    if low > high and patch.max_creators is None:
        changes["max_creators"] = low
    elif low > high and patch.min_creators is None:
        changes["min_creators"] = high
    if patch.min_rising_topic_budget_share is not None:
        changes |= {
            "rising_floor": patch.min_rising_topic_budget_share,
            "rising_floor_is_default": False,
        }
    if patch.objective_mode is not None:
        w_reach, w_eng = OBJECTIVE_WEIGHTS[patch.objective_mode]
        changes |= {
            "objective_mode": patch.objective_mode,
            "weight_reach": w_reach,
            "weight_engagement": w_eng,
        }
    include, exclude = (
        set(patch.force_include_creator_ids),
        set(patch.force_exclude_creator_ids),
    )
    if include & exclude:
        raise AppError(
            422, "CONFLICTING_OVERRIDES", "A creator cannot be both included and excluded."
        )
    changes["force_include"] = frozenset((cfg.force_include | include) - exclude)
    changes["force_exclude"] = frozenset((cfg.force_exclude | exclude) - include)
    changes["override_guardrails"] = cfg.override_guardrails or patch.override_guardrails
    new = cfg.updated(**changes)
    if new.min_creators > new.max_creators:
        raise AppError(422, "CONFLICTING_OVERRIDES", "min_creators cannot exceed max_creators.")
    return new


def solve_or_explain(candidates: Sequence[Candidate], cfg: SolverConfig) -> Solution:
    """Solve, or raise a 422 carrying a diagnosis and verified recovery patches."""
    known = {c.creator_id: c for c in candidates}
    unknown = sorted((cfg.force_include | cfg.force_exclude) - known.keys())
    if unknown:
        raise AppError(
            422, "UNKNOWN_CREATOR", "Some creators are not in this pool.", creator_ids=unknown
        )
    blocked = {
        i: guardrail_codes(known[i], cfg)
        for i in sorted(cfg.force_include)
        if not is_eligible(known[i], cfg)
    }
    if blocked:
        unsafe = [i for i, codes in blocked.items() if "SAFETY_GATE_FAILED" in codes]
        raise AppError(
            422,
            "SAFETY_GATE_NOT_OVERRIDABLE" if unsafe else "GUARDRAIL_OVERRIDE_REQUIRED",
            "The brand-safety gate cannot be overridden."
            if unsafe
            else "These creators were flagged for review. Confirm with override_guardrails=true.",
            blocked_creators=blocked,
        )
    eligible = sum(is_eligible(c, cfg) for c in candidates)
    if eligible < cfg.min_creators:
        raise AppError(
            422,
            "INSUFFICIENT_ELIGIBLE_CREATORS",
            f"Only {eligible} of {len(candidates)} creators pass the active guardrails; "
            f"the plan needs at least {cfg.min_creators}.",
            eligible=eligible,
            pool_size=len(candidates),
            pruned_by_guardrail=pruned_counts(candidates, cfg),
            recovery_patches=[p.model_dump() for p in recovery_patches(candidates, cfg)],
        )
    try:
        return solve(candidates, cfg)
    except InfeasibleError as exc:
        raise AppError(
            422,
            "OPTIMIZATION_INFEASIBLE",
            "No plan satisfies every constraint at this budget.",
            slack_diagnosis=elastic_slacks(candidates, cfg),
            recovery_patches=[p.model_dump() for p in recovery_patches(candidates, cfg)],
        ) from exc


def empty_pool_message(simulated: bool) -> str:
    if simulated:
        return (
            "No demo creators are loaded. Run the seed, or set INTEL_ADAPTER=local "
            "and AUDITOR_ADAPTER=local to use a loaded real corpus."
        )
    return "No real creators are loaded. Run the corpus loader, or set INTEL_ADAPTER=mock."


def compose_plan(
    candidates: Sequence[Candidate],
    cfg: SolverConfig,
    sol: Solution,
    *,
    campaign_id: str,
    version: int,
    parent: OptimizationRun | None,
    regime: PricingRegime,
    provenance: dict[str, Any],
    changes: PlanPatch | None = None,
) -> PlanResponse:
    by_id = {c.creator_id: c for c in candidates}
    delta = None
    if parent is not None and parent.response_json is not None:
        old = {a["creator_id"]: a["posts_allocated"] for a in parent.response_json["allocations"]}
        delta = plan_delta(by_id, old, sol.posts, cfg.budget_inr)
    return PlanResponse(
        plan_id=new_id("pln"),
        campaign_id=campaign_id,
        version=version,
        parent_plan_id=parent.plan_id if parent else None,
        status="optimal",
        created_at=datetime.now(UTC),
        objective_mode=cfg.objective_mode,
        changes=changes,
        limits=PlanLimits(
            min_brand_fit=cfg.min_brand_fit,
            min_reliability=cfg.min_reliability,
            min_creators=cfg.min_creators,
            max_creators=cfg.max_creators,
        ),
        solver_metadata=SolverMetadata(
            solve_time_ms=round(sol.solve_time_ms, 2),
            mip_gap=sol.mip_gap,
            utopia_views_eff=round(sol.utopia_views, 1),
            utopia_eng_eff=round(sol.utopia_eng, 1),
            pareto_reach_pct=round(100 * sol.achieved_views / sol.utopia_views, 2),
            pareto_engagement_pct=round(100 * sol.achieved_eng / sol.utopia_eng, 2),
        ),
        provenance_flags=ProvenanceFlags(
            pricing_regime=regime, relaxed_defaults=list(sol.relaxed_defaults), **provenance
        ),
        summary=summarize(by_id, sol.posts, cfg.budget_inr),
        allocations=build_allocations(by_id, sol, cfg),
        exclusions=build_exclusions(by_id, sol, cfg),
        delta_vs_parent=delta,
    )


class Planner:
    def __init__(self, session: AsyncSession, gateway: AgentGateway, settings: Settings) -> None:
        self.session, self.gateway, self.settings = session, gateway, settings

    # ---- Evidence -------------------------------------------------------------------------

    async def _intel(self, ids: list[str]) -> tuple[list[CreatorPrediction] | None, bool]:
        try:
            result = (await self.gateway.predict(ids)).predictions
            return (result, False) if result else (None, True)
        except AgentUnavailableError:
            return None, True

    async def _audit(
        self, brief: str, keywords: list[str], ids: list[str]
    ) -> tuple[tuple[str, list[CreatorAudit]] | None, bool]:
        try:
            r = await self.gateway.assess(brief, keywords, ids)
            return ((r.auditor_version, r.assessments), False) if r.assessments else (None, True)
        except AgentUnavailableError:
            return None, True

    async def _heuristic_audits(
        self, creators: Sequence[Creator], category: str | None
    ) -> list[CreatorAudit]:
        """Conservative stand-in when the Auditor is down and nothing is cached."""
        stats = await evidence_repo.view_dispersion(self.session, [c.creator_id for c in creators])
        note = (
            "Campaign Auditor unavailable: conservative view-dispersion estimate; review manually."
        )
        out = []
        for c in creators:
            posts, cv = stats.get(c.creator_id, (0, 0.0))
            if posts < 5:
                continue
            steady = cv <= 1.0
            topic = TOPIC_BY_SLUG.get(c.primary_topic_slug)
            on_topic = topic is not None and topic.category == category
            out.append(
                CreatorAudit(
                    creator_id=c.creator_id,
                    reliability_score=0.76 if steady else 0.60,
                    anomaly_severity="low" if steady else "medium",
                    brand_fit_score=0.72 if on_topic else 0.40,
                    safety_pass=True,
                    evidence=[note],
                    warnings=[note],
                    confidence=0.2,
                )
            )
        return out

    async def _gather(
        self,
        campaign_id: str,
        brief: str,
        spec: CampaignSpec,
        regime: PricingRegime,
        emit: Emit = _silent,
    ) -> tuple[list[Candidate], dict[str, Any], datetime | None]:
        simulated = self.settings.intel_adapter == "mock"
        creators = await evidence_repo.active_creators(self.session, simulated=simulated)
        if not creators:
            raise AppError(503, "CREATOR_POOL_EMPTY", empty_pool_message(simulated))
        ids = [c.creator_id for c in creators]
        keywords = spec.product_keywords or [(spec.product_category or "").replace("_", " ")]

        emit("pool", {"creators": len(ids), "simulated": simulated})

        async def intel() -> tuple[list[CreatorPrediction] | None, bool]:
            result = await self._intel(ids)
            emit("influencer_intel", {"creators": len(result[0] or []), "degraded": result[1]})
            return result

        async def audit() -> tuple[tuple[str, list[CreatorAudit]] | None, bool]:
            result = await self._audit(brief, keywords, ids)
            rows = result[0][1] if result[0] else []
            emit("campaign_auditor", {"creators": len(rows), "degraded": result[1]})
            return result

        async def scout() -> dict[str, TopicTrend]:
            result = await forecast_slugs(
                self.session,
                [c.primary_topic_slug for c in creators],
                date.today(),
                spec.campaign_duration_weeks,
            )
            rising = sorted(
                (t for t in result.values() if t.direction == "rising"),
                key=lambda t: -t.forecast_growth_pct,
            )
            emit(
                "trend_scout",
                {
                    "topics": len(result),
                    "rising": [
                        {"topic_slug": t.topic_slug, "growth_pct": t.forecast_growth_pct}
                        for t in rising
                    ],
                },
            )
            return result

        # The DB session is not concurrency-safe, so only the Trend Scout branch uses it here.
        (preds, intel_down), (audits, audit_down), trends = await asyncio.gather(
            intel(), audit(), scout()
        )
        degraded = []
        if intel_down:
            degraded.append("influencer_intel")
            preds = await evidence_repo.cached_predictions(self.session, ids)
        elif preds:
            await evidence_repo.save_predictions(self.session, preds)
        if audit_down:
            degraded.append("campaign_auditor")
            rows = await evidence_repo.cached_audits(self.session, campaign_id, ids)
            version = "cached" if rows else "dispersion_heuristic"
            rows = rows or await self._heuristic_audits(creators, spec.product_category)
        else:
            assert audits is not None
            version, rows = audits
            await evidence_repo.save_audits(self.session, campaign_id, version, rows)
        if not preds or not rows:
            raise AppError(
                503,
                "AGENT_DEGRADED",
                "A planning agent is unavailable and no cached evidence exists. Retry shortly.",
                degraded_agents=degraded,
            )
        candidates = self._join(creators, preds, rows, trends, regime)
        provenance = {
            "predictions_source": preds[0].model_version,
            "auditor_source": version,
            "trends_simulated": any(t.is_simulated for t in trends.values()),
            "creators_are_simulated": simulated,
            "degraded_agents": degraded,
        }
        expiries = [c.expires_at for c in creators if c.expires_at]
        return candidates, provenance, min(expiries, default=None)

    @staticmethod
    def _join(
        creators: Sequence[Creator],
        preds: Sequence[CreatorPrediction],
        audits: Sequence[CreatorAudit],
        trends: dict[str, TopicTrend],
        regime: PricingRegime,
    ) -> list[Candidate]:
        pred_by, audit_by = {p.creator_id: p for p in preds}, {a.creator_id: a for a in audits}
        out = []
        for c in creators:
            pred, audit = pred_by.get(c.creator_id), audit_by.get(c.creator_id)
            price = first_post_price(regime, c.latest_followers, c.median_recent_views)
            if pred is None or audit is None or price is None:
                continue
            out.append(
                Candidate(
                    creator_id=c.creator_id,
                    display_alias=c.display_alias,
                    tier=c.tier,
                    followers=c.latest_followers,
                    slot_costs=slot_costs(price),
                    prediction=pred,
                    audit=audit,
                    trend=trends[c.primary_topic_slug],
                    is_simulated=c.is_simulated,
                )
            )
        return out

    # ---- Narrative ------------------------------------------------------------------------

    async def _narrate(self, plan: PlanResponse) -> Narrative:
        payload = plan.model_dump(
            mode="json",
            include={"summary", "allocations", "exclusions", "delta_vs_parent"},
            exclude={"allocations": {"__all__": {"slot_evidence", "feature_drivers"}}},
        )
        payload["exclusions"] = payload["exclusions"][:10]
        key = self.settings.gemini_api_key
        narrator = GroundedNarrator(
            model_name=self.settings.gemini_model, api_key=key.get_secret_value() if key else ""
        )
        try:
            r = await asyncio.wait_for(
                asyncio.to_thread(narrator.narrate, payload), self.settings.gemini_timeout_seconds
            )
        except TimeoutError:
            offline = GroundedNarrator(model_name=self.settings.gemini_model, api_key="")
            r = offline.narrate(payload)
            return Narrative(
                narrator_model=r.narrator_model,
                grounding_verified=r.grounding_verified,
                executive_summary=r.executive_summary,
                fallback_reason="timeout",
            )
        return Narrative(
            narrator_model=r.narrator_model,
            grounding_verified=r.grounding_verified,
            executive_summary=r.executive_summary,
            fallback_reason=r.fallback_reason,
        )

    # ---- Use cases ------------------------------------------------------------------------

    async def generate(
        self, campaign_id: str, req: GeneratePlanRequest, emit: Emit = _silent
    ) -> PlanResponse:
        campaign = await plan_repo.get_campaign(self.session, campaign_id)
        if campaign.status != "ready_to_optimize":
            raise AppError(
                409,
                "CAMPAIGN_NEEDS_CLARIFICATION",
                "Answer the follow-up questions before generating a plan.",
                follow_up_questions=[q.model_dump() for q in campaign.follow_up_questions],
            )
        defaults = {d.field for d in campaign.inferred_defaults}
        cfg = SolverConfig.from_spec(campaign.campaign_spec, defaults)
        if req.override_constraints:
            cfg = apply_patch(cfg, req.override_constraints)
        candidates, provenance, expires = await self._gather(
            campaign_id, campaign.raw_brief, campaign.campaign_spec, req.pricing_regime, emit
        )
        emit(
            "guardrails",
            {
                "eligible": sum(is_eligible(c, cfg) for c in candidates),
                "pool": len(candidates),
                "set_aside": pruned_counts(candidates, cfg),
            },
        )
        await self.session.commit()  # Keep fresh agent evidence even if the solve is infeasible.
        sol = await asyncio.to_thread(solve_or_explain, candidates, cfg)
        emit(
            "optimizer",
            {
                "creators": len(sol.posts),
                "posts": sum(sol.posts.values()),
                "solve_time_ms": round(sol.solve_time_ms, 1),
            },
        )
        plan = compose_plan(
            candidates,
            cfg,
            sol,
            campaign_id=campaign_id,
            version=1,
            parent=None,
            regime=req.pricing_regime,
            provenance=provenance,
        )
        if req.include_narrative:
            plan.narrative = await self._narrate(plan)
        await plan_repo.save_plan(
            self.session,
            plan,
            root_plan_id=plan.plan_id,
            config=cfg.model_dump(mode="json"),
            snapshot={
                "candidates": _CANDIDATES.dump_python(candidates, mode="json"),
                "provenance": provenance,
            },
            expires_at=expires,
            revision=None,
        )
        await self.session.commit()
        _remember(plan.plan_id, Evidence(candidates, provenance))
        return plan

    async def _load(self, plan_id: str) -> tuple[OptimizationRun, OptimizationRun, Evidence]:
        """A plan, its root and the evidence they share. The database decides if it expired."""
        run = await plan_repo.get_run(self.session, plan_id)
        root = (
            run
            if run.root_plan_id == plan_id
            else await plan_repo.get_run(self.session, run.root_plan_id)
        )
        expired = root.evidence_expires_at and root.evidence_expires_at <= datetime.now(UTC)
        evidence = None if expired else _EVIDENCE.get(root.plan_id)
        snapshot = (
            None
            if expired or evidence
            else await plan_repo.get_snapshot(self.session, root.plan_id)
        )
        if snapshot is not None:
            candidates = await asyncio.to_thread(
                _CANDIDATES.validate_python, snapshot["candidates"]
            )
            evidence = Evidence(candidates, snapshot["provenance"])
        if evidence is None:
            _EVIDENCE.pop(root.plan_id, None)
            raise AppError(410, "EVIDENCE_EXPIRED", "Evidence expired. Generate a new plan.")
        return run, root, _remember(root.plan_id, evidence)

    async def get(self, plan_id: str) -> PlanResponse:
        run = await plan_repo.get_run(self.session, plan_id)
        return PlanResponse.model_validate(run.response_json)

    async def revise(self, plan_id: str, req: RevisePlanRequest) -> PlanResponse:
        """Re-solve on the stored evidence snapshot; no agent is called again."""
        start = time.perf_counter()
        run, root, evidence = await self._load(plan_id)
        candidates = evidence.candidates
        patch = req.patch
        if req.revision_prompt:
            ids = [c.creator_id for c in candidates]
            patch = merge_patches(parse_revision(req.revision_prompt, ids), patch)
        if patch == PlanPatch():
            raise AppError(
                422,
                "REVISION_NOT_UNDERSTOOD",
                "I didn't catch a change there. Try a new budget, a goal like more reach, "
                "a number of creators, or a name such as “drop #154”.",
            )
        cfg = apply_patch(SolverConfig.model_validate(run.config_json), patch)
        sol = await asyncio.to_thread(solve_or_explain, candidates, cfg)
        plan = compose_plan(
            candidates,
            cfg,
            sol,
            campaign_id=run.campaign_id,
            version=run.version_num + 1,
            parent=run,
            regime=cast(PricingRegime, run.pricing_regime),
            provenance=evidence.provenance,
            changes=patch,
        )
        if req.include_narrative:
            plan.narrative = await self._narrate(plan)
        await plan_repo.save_plan(
            self.session,
            plan,
            root_plan_id=root.plan_id,
            config=cfg.model_dump(mode="json"),
            snapshot=None,
            expires_at=root.evidence_expires_at,
            revision=(req.revision_prompt, patch),
        )
        await self.session.commit()
        log.info("plan_revised", ms=round((time.perf_counter() - start) * 1000, 1))
        return plan

    async def curve(self, plan_id: str) -> BudgetCurveResponse:
        run, _, evidence = await self._load(plan_id)  # Also refuses expired evidence.
        if plan_id not in _CURVES:
            cfg = SolverConfig.model_validate(run.config_json)
            points = await asyncio.to_thread(budget_curve, evidence.candidates, cfg)
            _CURVES[plan_id] = BudgetCurveResponse(
                plan_id=plan_id, points=points, disclaimer=DISCLAIMER
            )
            while len(_CURVES) > 256:
                _CURVES.popitem(last=False)
        return _CURVES[plan_id]

    async def explain(self, plan_id: str, creator_id: str) -> ExplainResponse:
        run, _, evidence = await self._load(plan_id)
        by_id = {c.creator_id: c for c in evidence.candidates}
        if creator_id not in by_id:
            raise AppError(404, "CREATOR_NOT_FOUND", "This creator was not part of the plan pool.")
        plan = PlanResponse.model_validate(run.response_json)
        posts = {a.creator_id: a.posts_allocated for a in plan.allocations}
        cfg = SolverConfig.model_validate(run.config_json)
        cf = await asyncio.to_thread(counterfactual, by_id, posts, cfg, creator_id)
        selected = creator_id in posts
        exclusion = next((e for e in plan.exclusions if e.creator_id == creator_id), None)
        return ExplainResponse(
            plan_id=plan_id,
            creator_id=creator_id,
            selected=selected,
            exclusion_type=exclusion.exclusion_type if exclusion else None,
            allocation=next((a for a in plan.allocations if a.creator_id == creator_id), None),
            exclusion=exclusion,
            counterfactual_if_forced=None if selected else cf,
            counterfactual_if_removed=cf if selected else None,
        )

    async def compare_baseline(self, plan_id: str) -> BaselineCompareResponse:
        run, _, evidence = await self._load(plan_id)
        candidates = evidence.candidates
        plan = PlanResponse.model_validate(run.response_json)
        budget = plan.summary.budget_inr
        posts = top_followed(
            [(c.creator_id, float(c.followers or 0), c.slot_costs) for c in candidates], budget
        )
        base = summarize({c.creator_id: c for c in candidates}, posts, budget)

        def lift(a: float | None, b: float | None) -> float | None:
            return round(100 * (a - b) / b, 2) if a is not None and b else None

        p = plan.summary
        lifts = {
            "views_median": lift(p.expected_views.median, base.expected_views.median),
            "engagement_median": lift(
                p.expected_engagement.median, base.expected_engagement.median
            ),
            "cpm": lift(p.estimated_cpm_inr, base.estimated_cpm_inr),
            "cpe": lift(p.estimated_cpe_inr, base.estimated_cpe_inr),
        }
        self.session.add(
            EvaluationResult(
                eval_type="online_baseline",
                dataset_name="simulated"
                if plan.provenance_flags.creators_are_simulated
                else "live",
                budget_inr=budget,
                pricing_regime=cast(PricingRegime, run.pricing_regime),
                milp_metrics_json=p.model_dump(),
                baseline_metrics_json=base.model_dump(),
                lift_ci_json=lifts,
            )
        )
        await self.session.commit()
        return BaselineCompareResponse(
            comparison_type="predicted_plan",
            plan=p,
            baseline=base,
            baseline_creators=list(posts),
            lift_pct=lifts,
            disclaimer=DISCLAIMER,
        )
