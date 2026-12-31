"""Deterministic parsing of pushback such as 'cut it to ₹6 lakh and drop CR-07'."""

from __future__ import annotations

import re
from collections.abc import Iterable

from app.core.errors import AppError
from app.schemas.campaign import MAX_BUDGET_INR, MIN_BUDGET_INR
from app.schemas.common import ObjectiveMode
from app.schemas.plan import PlanPatch
from app.services.goal_parser.currency import extract_revised_budget_inr

# Matches ids (CR-07, cr_in_007) and the number people see in a creator's name (#007).
_CREATOR = re.compile(r"(?:\bcr[-_ ]?(?:(?:in|yn)[-_])?|#)0*(\d{1,4})\b", re.IGNORECASE)
_COUNT = r"\s+(\d{1,2})\s+(?:different\s+)?(?:creators|influencers|people)\b"
_COUNTS = (
    (r"\b(?:at least|min(?:imum)?(?: of)?|no fewer than)", ("min_creators",)),
    (r"\b(?:at most|max(?:imum)?(?: of)?|no more than|up to)", ("max_creators",)),
    (r"\b(?:exactly|only|just)", ("min_creators", "max_creators")),
)
_EXCLUDE = re.compile(
    r"\b(exclude|drop|remove|without|avoid|skip|not include|don'?t (?:include|use|want))\b",
    re.IGNORECASE,
)
_INCLUDE = re.compile(r"\b(include|add|keep|force|bring back|use|want)\b", re.IGNORECASE)
_MORE = r"\b(more|maximi[sz]e|focus on|prioriti[sz]e)\s+(the\s+)?"
_OBJECTIVES: tuple[tuple[str, ObjectiveMode], ...] = (
    (_MORE + r"engagement\s+and\s+reach\b", "balanced"),
    (_MORE + r"(reach|views|awareness)\b", "max_reach"),
    (_MORE + r"engagement\b", "max_engagement"),
    (r"\b(more|focus on|prioriti[sz]e)\s+(the\s+)?(trends|trending|buzz)\b", "trend_focused"),
)  # fmt: skip


def parse_revision(prompt: str, known_ids: Iterable[str]) -> PlanPatch:
    by_number = {int(m[1]): i for i in known_ids if (m := re.search(r"(\d+)$", i))}
    include: set[str] = set()
    exclude: set[str] = set()
    # "Why not include X?" is a request for X, not an exclusion.
    prompt = re.sub(r"\bwhy\s+(?:not|don'?t you|didn'?t you)\b", " ", prompt, flags=re.IGNORECASE)
    # Split on clause boundaries so each verb governs only its own creators.
    for clause in re.split(r"[.;\n]|,?\s+\b(?:and|but|then)\b\s+(?=[a-z']+\s)", prompt):
        ids = {by_number[int(m[1])] for m in _CREATOR.finditer(clause) if int(m[1]) in by_number}
        if not ids:
            continue
        if _EXCLUDE.search(clause):
            exclude |= ids
        elif _INCLUDE.search(clause):
            include |= ids
    prompt = _CREATOR.sub(" ", prompt)
    counts: dict[str, int] = {}
    for lead, fields in _COUNTS:
        if m := re.search(lead + _COUNT, prompt, re.IGNORECASE):
            n = int(m[1])
            if not 1 <= n <= 50:
                raise AppError(422, "CREATOR_COUNT_OUT_OF_RANGE", "Choose from 1 to 50 creators.")
            counts |= dict.fromkeys(fields, n)
            prompt = prompt.replace(m[0], " ")
    budget = extract_revised_budget_inr(prompt)
    if budget is not None and not MIN_BUDGET_INR <= budget <= MAX_BUDGET_INR:
        raise AppError(
            422, "BUDGET_OUT_OF_RANGE", "Budgets from ₹50,000 to ₹5 crore are supported."
        )
    mode = next((o for p, o in _OBJECTIVES if re.search(p, prompt, re.IGNORECASE)), None)
    return PlanPatch(
        budget_inr=budget,
        objective_mode=mode,
        min_creators=counts.get("min_creators"),
        max_creators=counts.get("max_creators"),
        force_include_creator_ids=sorted(include - exclude),
        force_exclude_creator_ids=sorted(exclude),
    )


def merge_patches(parsed: PlanPatch, explicit: PlanPatch) -> PlanPatch:
    """Structured UI fields win over anything inferred from prose."""
    merged = parsed.model_dump(exclude_none=True)
    for key, value in explicit.model_dump(exclude_none=True).items():
        if key.startswith("force_"):
            merged[key] = sorted({*merged.get(key, []), *value})
        else:
            merged[key] = value
    explicit_in = set(explicit.force_include_creator_ids)
    explicit_out = set(explicit.force_exclude_creator_ids)
    merged["force_exclude_creator_ids"] = [
        i for i in merged["force_exclude_creator_ids"] if i not in explicit_in
    ]
    merged["force_include_creator_ids"] = [
        i for i in merged["force_include_creator_ids"] if i not in explicit_out
    ]
    return PlanPatch.model_validate(merged)
