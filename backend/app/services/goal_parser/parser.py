"""Goal Parser: LLM semantics + deterministic numbers, policy and follow-ups."""

from __future__ import annotations

import re
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from app.adapters.ports import CategoryMatch
from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.campaign import (
    MAX_BUDGET_INR,
    MIN_BUDGET_INR,
    CampaignSpec,
    Clarifications,
    Constraints,
    FollowUpQuestion,
    InferredDefault,
    Objective,
    ProductCategory,
    TargetAudience,
)
from app.services.goal_parser.currency import extract_budget_inr
from app.services.goal_parser.extraction import RawGoalExtraction, deterministic_extraction
from app.services.goal_parser.llm import LLMUnavailableError, llm_extraction
from app.services.optimizer.types import OBJECTIVE_WEIGHTS, default_min_creators

# The kinds of creator in the pool, in the words used to look for them. Products outside these
# (food, travel, home...) need the manager to say whose followers are closest to their customers.
CREATOR_KINDS: dict[ProductCategory, str] = {
    "campus_lifestyle": "campus life and student creators",
    "tech_gadgets": "tech and gadget creators",
    "fitness_wellness": "fitness and workout creators",
    "beauty_skincare": "skincare and beauty creators",
    "mens_grooming": "men's grooming and style creators",
    "comedy_entertainment": "comedy and entertainment creators",
}
MIN_MATCHES = 8  # Fewer than this rarely leaves a plan once risk checks are applied.
MAX_OPTIONS = 4
_DURATION = re.compile(r"\b(\d{1,2}|a|one|two|three|next)\s*[- ]?(week|month)s?\b", re.IGNORECASE)
_WORD_NUM = {"a": 1, "one": 1, "next": 1, "two": 2, "three": 3}
_INDIA = re.compile(r"₹|\b(rs\.?|inr|lakhs?|crores?|india|indian|hindi)\b", re.IGNORECASE)


@dataclass
class ParsedGoal:
    spec: CampaignSpec
    source: str
    latency_ms: int
    defaults: list[InferredDefault]
    questions: list[FollowUpQuestion]
    notes: list[str]


def gate_input(brief: str) -> str:
    text = "".join(ch for ch in brief if ch.isprintable() or ch in "\n\t").strip()
    words = re.findall(r"[^\W\d_]{2,}", text)
    if len(words) < 3 or len({w.lower() for w in words}) < 3:
        raise AppError(
            422, "BRIEF_NOT_UNDERSTOOD", "Please describe the product and goal in a sentence."
        )
    return text


def _duration_weeks(text: str) -> int | None:
    m = _DURATION.search(text)
    if not m:
        return None
    raw = m[1].lower()
    count = int(raw) if raw.isdigit() else _WORD_NUM[raw]
    weeks = count * (4 if m[2].lower() == "month" else 1)
    return min(max(weeks, 1), 12)


def build_spec(
    brief: str,
    raw: RawGoalExtraction,
    clarifications: Clarifications | None,
    matches: Sequence[CategoryMatch] | None = None,
) -> tuple[CampaignSpec, list[InferredDefault], list[FollowUpQuestion], list[str]]:
    """Pure policy: turn semantics plus regex numbers into a typed spec."""
    answers = clarifications or Clarifications()
    defaults: list[InferredDefault] = []
    questions: list[FollowUpQuestion] = []
    notes: list[str] = []

    def default(field: str, value: Any, reason: str) -> Any:
        defaults.append(InferredDefault(field=field, value=value, reason=reason))
        return value

    budget = answers.budget_inr or extract_budget_inr(brief)
    if budget is not None and not MIN_BUDGET_INR <= budget <= MAX_BUDGET_INR:
        notes.append(f"budget_out_of_range:{budget}")
        budget = None
    if budget is None:
        text = (
            "Budgets from ₹50,000 to ₹5 crore are supported. What budget should I plan for?"
            if notes
            else "What is your total creator budget?"
        )
        questions.append(
            FollowUpQuestion(field="budget_inr", question=text, options=[600_000, 1_000_000])
        )

    category = answers.product_category or raw.product_category
    keywords = raw.product_keywords
    if answers.product_category in CREATOR_KINDS:
        keywords = [CREATOR_KINDS[answers.product_category]]
    elif category in (None, "other") or (
        sum(m.fitting for m in matches) < MIN_MATCHES if matches else category not in CREATOR_KINDS
    ):
        ask = "Whose followers are closest to your customers?"
        if category not in (None, "other"):
            ask = f"Few of our creators cover this product. {ask}"
        ranked = [m.category for m in matches or () if m.category in CREATOR_KINDS]
        questions.append(
            FollowUpQuestion(
                field="product_category",
                question=ask,
                options=[*(ranked or CREATOR_KINDS)][:MAX_OPTIONS],
            )
        )

    mode = raw.objective or default(
        "objective.mode", "balanced", "No goal stated; weighing reach and engagement equally."
    )
    w_reach, w_eng = OBJECTIVE_WEIGHTS[mode]
    default("platforms", ["youtube"], "YouTube is where real-post predictions are available.")
    weeks = _duration_weeks(brief) or default(
        "campaign_duration_weeks", 4, "No duration stated; planning for four weeks."
    )
    if raw.avoid_suspicious_engagement is False:
        default(
            "constraints.avoid_high_anomaly",
            True,
            "Creators with unusual engagement patterns are held back for review by default.",
        )
    default(
        "constraints.max_single_creator_budget_share",
        0.35,
        "Prevents concentrating the budget in one creator.",
    )
    min_creators = default(
        "constraints.min_creators",
        default_min_creators(budget or 1_000_000),
        "Spreads risk across several creators at this budget.",
    )
    if mode == "trend_focused":
        rising = 0.75
    else:
        rising = default(
            "constraints.min_rising_topic_budget_share",
            0.60,
            "Favours growing topics; relaxed automatically if too few creators qualify.",
        )
    audience: dict[str, Any] = {
        "geo_country": "IN" if _INDIA.search(brief) or answers.budget_inr else "GLOBAL"
    }
    if raw.age_band:
        audience["age_band"] = raw.age_band
    if raw.persona:
        audience["persona"] = re.sub(r"[^a-z0-9]+", "_", raw.persona.lower()).strip("_")

    spec = CampaignSpec(
        brand_positioning=raw.brand_positioning or "mass_market",
        product_category=category,
        product_keywords=[k.strip().lower()[:40] for k in keywords if k.strip()],
        target_audience=TargetAudience(**audience),
        budget_inr=budget,
        campaign_duration_weeks=weeks,
        objective=Objective(
            mode=mode,
            weight_reach=w_reach,
            weight_engagement=w_eng,
            risk_aversion_lambda=0.50 if raw.conservative else 0.35,
        ),
        constraints=Constraints(min_creators=min_creators, min_rising_topic_budget_share=rising),
    )
    return spec, defaults, questions, notes


async def parse_goal(
    settings: Settings,
    brief: str,
    clarifications: Clarifications | None = None,
    rank: Callable[[str], Awaitable[list[CategoryMatch] | None]] | None = None,
) -> ParsedGoal:
    """``rank`` orders the kinds of creator by closeness to the brief, when that is available."""
    start = time.perf_counter()
    text = gate_input(brief)
    rules = deterministic_extraction(text)
    try:
        raw, source = await llm_extraction(settings, text)
        # Rules backstop omissions; an LLM can never switch a stated safety request off.
        raw = raw.model_copy(
            update={
                "product_category": raw.product_category or rules.product_category,
                "product_keywords": raw.product_keywords or rules.product_keywords,
                "avoid_suspicious_engagement": raw.avoid_suspicious_engagement
                or rules.avoid_suspicious_engagement,
            }
        )
    except LLMUnavailableError:
        raw, source = rules, "deterministic_fallback"
    if not raw.is_campaign_brief and not rules.is_campaign_brief:
        raise AppError(
            422,
            "BRIEF_NOT_UNDERSTOOD",
            "This does not look like a campaign brief. Tell me the product, audience and budget.",
        )
    answered = clarifications is not None and clarifications.product_category is not None
    matches = await rank(text) if rank and not answered else None
    spec, defaults, questions, notes = build_spec(text, raw, clarifications, matches)
    latency = round((time.perf_counter() - start) * 1000)
    return ParsedGoal(spec, source, latency, defaults, questions, notes)
