"""Deterministic Evidence Builder: rationales, exclusions, totals and counterfactuals."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from statistics import median

from app.adapters.narrator import format_compact, format_inr
from app.schemas.common import Interval
from app.schemas.plan import (
    Allocation,
    AuditEvidence,
    Counterfactual,
    Exclusion,
    PlanDelta,
    PlanSummary,
    SlotEvidence,
    TrendEvidence,
)
from app.services.optimizer.solver import guardrail_codes, solve
from app.services.optimizer.types import (
    DIMINISHING,
    Candidate,
    InfeasibleError,
    Solution,
    SolverConfig,
)

COLD_START_POSTS = 5


def spend_for(c: Candidate, posts: int) -> int:
    return sum(c.slot_costs[:posts])


def _views(c: Candidate, n: int) -> Interval:
    p = c.prediction
    return Interval(
        low=p.pred_views_low * n, median=p.pred_views_med * n, high=p.pred_views_high * n
    )


def _eng(c: Candidate, n: int) -> Interval:
    p = c.prediction
    return Interval(low=p.pred_eng_low * n, median=p.pred_eng_med * n, high=p.pred_eng_high * n)


def _total(items: Sequence[Interval]) -> Interval:
    return Interval(
        low=round(sum(i.low for i in items)),
        median=round(sum(i.median for i in items)),
        high=round(sum(i.high for i in items)),
    )


def summarize(
    by_id: Mapping[str, Candidate], posts: Mapping[str, int], budget_inr: int
) -> PlanSummary:
    spend = sum(spend_for(by_id[i], n) for i, n in posts.items())
    views = _total([_views(by_id[i], n) for i, n in posts.items()])
    eng = _total([_eng(by_id[i], n) for i, n in posts.items()])
    return PlanSummary(
        budget_inr=budget_inr,
        total_spend_inr=spend,
        unspent_inr=budget_inr - spend,
        budget_utilization_pct=round(100 * spend / budget_inr, 2),
        creators_selected=len(posts),
        total_posts=sum(posts.values()),
        expected_views=views,
        expected_engagement=eng,
        estimated_cpm_inr=round(spend / views.median * 1000, 2) if views.median else None,
        estimated_cpe_inr=round(spend / eng.median, 2) if eng.median else None,
    )


def _trend(c: Candidate) -> TrendEvidence:
    t = c.trend
    return TrendEvidence(
        topic_slug=t.topic_slug,
        direction=t.direction,
        forecast_growth_pct=t.forecast_growth_pct,
        confidence=t.confidence,
        multiplier=t.multiplier,
    )


def _audit(c: Candidate) -> AuditEvidence:
    a = c.audit
    return AuditEvidence(
        brand_fit=a.brand_fit_score,
        reliability=a.reliability_score,
        anomaly_severity=a.anomaly_severity,
        safety_pass=a.safety_pass,
        anomaly_indicators=a.anomaly_indicators,
        evidence=a.evidence,
        warnings=a.warnings,
    )


def _utility_per_lakh(c: Candidate, k: int, cfg: SolverConfig, sol: Solution) -> float:
    v, e = c.effective(cfg.risk_lambda)
    utility = DIMINISHING[k] * (
        cfg.weight_reach * v / sol.utopia_views + cfg.weight_engagement * e / sol.utopia_eng
    )
    return round(utility / (c.slot_costs[k] / 100_000), 4)


def _slots(c: Candidate, n: int, cfg: SolverConfig, sol: Solution) -> list[SlotEvidence]:
    slots = []
    for k in range(cfg.max_posts):
        cost = c.slot_costs[k]
        if k < n:
            reason = "Purchased."
        elif k > n:
            reason = f"Requires post {k} first."
        elif spend_for(c, k + 1) > cfg.max_share * cfg.budget_inr:
            reason = f"Would exceed the {cfg.max_share:.0%} single-creator cap."
        elif sol.spend_inr + cost > cfg.budget_inr:
            reason = "Does not fit the remaining budget; other posts earn more per rupee."
        else:
            reason = "Would breach the rising-topic spend floor."
        slots.append(
            SlotEvidence(
                slot=k + 1,
                cost_inr=cost,
                marginal_utility_per_lakh=_utility_per_lakh(c, k, cfg, sol),
                purchased=k < n,
                reason=reason,
            )
        )
    return slots


def build_allocations(
    by_id: Mapping[str, Candidate], sol: Solution, cfg: SolverConfig
) -> list[Allocation]:
    out = []
    for cid, n in sol.posts.items():
        c = by_id[cid]
        spend = spend_for(c, n)
        slots = _slots(c, n, cfg, sol)
        overridden = bool(guardrail_codes(c, cfg))
        text = (
            f"Selected for {n} post(s) ({format_inr(spend)}): brand fit "
            f"{c.audit.brand_fit_score:.2f}, reliability {c.audit.reliability_score:.2f}, "
            f"{c.trend.direction} '{c.trend.topic_slug}' demand "
            f"({c.trend.forecast_growth_pct:+.1f}%, M={c.trend.multiplier:.3f})."
        )
        if n < len(slots):
            text += f" Post {n + 1} skipped: {slots[n].reason}"
        if cid in cfg.force_include:
            text += " Included at the manager's request."
        if overridden:
            text += " Auditor guardrail overridden by the manager; manual review recommended."
        out.append(
            Allocation(
                creator_id=cid,
                display_alias=c.display_alias,
                tier=c.tier,
                posts_allocated=n,
                allocated_spend_inr=spend,
                budget_share_pct=round(100 * spend / cfg.budget_inr, 2),
                predicted_views=_views(c, n),
                predicted_engagement=_eng(c, n),
                trend_evidence=_trend(c),
                audit_evidence=_audit(c),
                slot_evidence=slots,
                feature_drivers=c.prediction.top_feature_drivers,
                guardrail_overridden=overridden,
                cold_start=(c.prediction.sample_posts_used or 0) < COLD_START_POSTS
                and c.prediction.sample_posts_used is not None,
                deterministic_rationale=text,
            )
        )
    return sorted(out, key=lambda a: -a.allocated_spend_inr)


def _guardrail_detail(c: Candidate, codes: list[str], cfg: SolverConfig) -> str:
    a = c.audit
    parts = {
        "SAFETY_GATE_FAILED": "brand-safety screen needs manual compliance review",
        "HIGH_ANOMALY_FLAG": "unusual engagement pattern flagged for human review",
        "RELIABILITY_BELOW_MIN": (
            f"reliability {a.reliability_score:.2f} < minimum {cfg.min_reliability:.2f}"
        ),
        "BRAND_FIT_BELOW_MIN": (
            f"brand fit {a.brand_fit_score:.2f} < minimum {cfg.min_brand_fit:.2f}"
        ),
    }
    return "; ".join(parts[code] for code in codes)


def _views_per_1000(c: Candidate) -> float:
    return 1000 * c.prediction.pred_views_med / c.slot_costs[0]


def _supporters(
    c: Candidate, codes: Sequence[str], typical: float | None, cfg: SolverConfig
) -> list[str]:
    """Agents that wanted a relevant creator the Auditor held back as risky."""
    risk = {"HIGH_ANOMALY_FLAG", "RELIABILITY_BELOW_MIN", "SAFETY_GATE_FAILED"}
    if not risk & set(codes) or c.audit.brand_fit_score < cfg.min_brand_fit:
        return []
    agents = []
    if c.trend.direction == "rising":
        agents.append("trend_scout")
    if typical is not None and _views_per_1000(c) >= typical:
        agents.append("influencer_intel")
    return agents


def build_exclusions(
    by_id: Mapping[str, Candidate], sol: Solution, cfg: SolverConfig
) -> list[Exclusion]:
    ranked: list[tuple[int, float, Exclusion]] = []
    # What the plan typically gets for its money: the bar for calling a forecast attractive.
    typical = median(_views_per_1000(by_id[i]) for i in sol.posts) if sol.posts else None
    for cid, c in by_id.items():
        if cid in sol.posts:
            continue
        utility = _utility_per_lakh(c, 0, cfg, sol)
        codes = guardrail_codes(c, cfg)
        supporters: list[str] = []
        if cid in cfg.force_exclude:
            kind, codes, detail = "manager_override", ["MANAGER_EXCLUDED"], "Excluded by you."
        elif codes:
            kind = "guardrail"
            detail = f"Filtered by Campaign Auditor: {_guardrail_detail(c, codes, cfg)}."
            supporters = _supporters(c, codes, typical, cfg)
            if "trend_scout" in supporters:
                detail += (
                    f" Trend Scout is positive ('{c.trend.topic_slug}' "
                    f"{c.trend.forecast_growth_pct:+.1f}%)."
                )
            if "influencer_intel" in supporters:
                detail += (
                    f" Influencer Intel is positive ({_views_per_1000(c):,.0f} forecast views per "
                    f"₹1,000; the chosen creators' median is {typical:,.0f})."
                )
            if supporters:
                detail += " Risk guardrails take precedence over trend momentum and reach."
        else:
            kind = "economic_tradeoff"
            cap = cfg.max_share * cfg.budget_inr
            if c.slot_costs[0] > cap:
                codes = ["PRICE_ABOVE_CREATOR_CAP"]
                detail = (
                    f"One post costs {format_inr(c.slot_costs[0])}, above the "
                    f"{format_inr(cap)} single-creator cap."
                )
            else:
                codes = ["LOWER_MARGINAL_UTILITY_PER_INR"]
                detail = (
                    f"Eligible, but the best mix within budget and constraints left it out "
                    f"(first-post utility per ₹1L: {utility:.4f})."
                )
        exclusion = Exclusion.model_validate(
            {
                "creator_id": cid,
                "display_alias": c.display_alias,
                "tier": c.tier,
                "exclusion_type": kind,
                "reason_codes": codes,
                "detail": detail,
                "agent_disagreement": bool(supporters),
                "supported_by": supporters,
                "trend_evidence": _trend(c),
                "audit_evidence": _audit(c),
            }
        )
        severe = c.audit.anomaly_severity == "high"
        order = (0 if severe else 1) if supporters else 2 if kind == "guardrail" else 3
        ranked.append((order, -utility, exclusion))
    return [e for _, _, e in sorted(ranked, key=lambda r: (r[0], r[1], r[2].creator_id))]


def plan_delta(
    by_id: Mapping[str, Candidate], old: Mapping[str, int], new: Mapping[str, int], budget: int
) -> PlanDelta:
    a, b = summarize(by_id, old, budget), summarize(by_id, new, budget)
    return PlanDelta(
        spend_delta_inr=b.total_spend_inr - a.total_spend_inr,
        views_median_delta=b.expected_views.median - a.expected_views.median,
        eng_median_delta=b.expected_engagement.median - a.expected_engagement.median,
        creators_added=sorted(set(new) - set(old)),
        creators_dropped=sorted(set(old) - set(new)),
        post_count_changes={
            i: (old[i], new[i]) for i in sorted(set(old) & set(new)) if old[i] != new[i]
        },
    )


def counterfactual(
    by_id: Mapping[str, Candidate], posts: Mapping[str, int], cfg: SolverConfig, creator_id: str
) -> Counterfactual:
    """Re-solve with the creator forced in (if absent) or out (if present)."""
    c = by_id[creator_id]
    selected = creator_id in posts
    codes = guardrail_codes(c, cfg)
    if not selected and "SAFETY_GATE_FAILED" in codes:
        return Counterfactual(
            feasible=False, summary="The brand-safety gate cannot be overridden for this creator."
        )
    if selected:
        alt = cfg.updated(
            force_exclude=cfg.force_exclude | {creator_id},
            force_include=cfg.force_include - {creator_id},
        )
    else:
        alt = cfg.updated(
            force_include=cfg.force_include | {creator_id},
            force_exclude=cfg.force_exclude - {creator_id},
            override_guardrails=cfg.override_guardrails or bool(codes),
        )
    verb = "Removing" if selected else "Forcing in"
    try:
        sol = solve(list(by_id.values()), alt)
    except InfeasibleError:
        return Counterfactual(
            feasible=False,
            requires_guardrail_override=bool(codes) and not selected,
            summary=f"{verb} {creator_id} leaves no plan that satisfies every constraint.",
        )
    d = plan_delta(by_id, posts, sol.posts, cfg.budget_inr)
    s = summarize(by_id, sol.posts, cfg.budget_inr)
    dropped = [i for i in d.creators_dropped if i != creator_id]
    added = [i for i in d.creators_added if i != creator_id]
    changes = f"; drops {', '.join(dropped)}" if dropped else ""
    changes += f"; adds {', '.join(added)}" if added else ""

    def signed(value: float) -> str:
        return f"{'+' if value >= 0 else '-'}{format_compact(abs(value))}"

    return Counterfactual(
        feasible=True,
        required_spend_inr=None if selected else spend_for(c, sol.posts[creator_id]),
        displaced_creators=dropped,
        added_creators=added,
        post_reductions={
            i: {"from": old, "to": new}
            for i, (old, new) in d.post_count_changes.items()
            if new < old
        },
        median_views_delta=d.views_median_delta,
        median_engagement_delta=d.eng_median_delta,
        new_cpm_inr=s.estimated_cpm_inr,
        new_cpe_inr=s.estimated_cpe_inr,
        requires_guardrail_override=bool(codes) and not selected,
        summary=(
            f"{verb} {creator_id} changes median views by {signed(d.views_median_delta)} and "
            f"median engagement by {signed(d.eng_median_delta)}{changes}."
        ),
    )
