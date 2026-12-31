"""Deterministic Indian-currency extraction. This, not the LLM, decides the budget."""

from __future__ import annotations

import re

_MULT = {
    "k": 1e3, "thousand": 1e3, "l": 1e5, "lac": 1e5, "lacs": 1e5, "lakh": 1e5, "lakhs": 1e5,
    "cr": 1e7, "crore": 1e7, "crores": 1e7,
}  # fmt: skip
_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty-five": 25,
    "thirty": 30, "forty": 40, "fifty": 50,
}  # fmt: skip
_SUFFIX = r"lakhs?|lacs?|crores?|cr|thousand|l|k"
_NUM = r"\d+(?:,\d+)*(?:\.\d+)?"
_AMOUNT = re.compile(
    rf"(?P<cur>₹|\brs\.?|\binr\b)?\s*(?<![\d.,\w])(?P<num>{_NUM})\s*(?P<suf>{_SUFFIX})?(?![\w])"
    rf"(?:\s*(?:-|–|to)\s*(?:₹|rs\.?|inr)?\s*(?P<num2>{_NUM})\s*(?P<suf2>{_SUFFIX})(?![\w]))?"
    r"(?P<slash>\s*/-)?",
    re.IGNORECASE,
)
_WORD_AMOUNT = re.compile(
    rf"\b(?P<word>{'|'.join(sorted(_WORDS, key=len, reverse=True))})"
    r"\s+(?P<suf>lakhs?|lacs?|crores?)\b",
    re.IGNORECASE,
)
_CUE = re.compile(r"\b(budget|spend|have|invest|allocate|total|upto|up to|under)\b", re.IGNORECASE)
_NOT_MONEY = re.compile(
    r"^\s*(followers|subscribers|subs|views|creators|influencers|posts|students|people|likes|"
    r"years?|weeks?|days?|months?|%)",
    re.IGNORECASE,
)


def _value(num: str, suffix: str | None) -> float:
    return float(num.replace(",", "")) * _MULT.get((suffix or "").lower(), 1.0)


def extract_amounts(text: str) -> list[tuple[int, int]]:
    """Return ``(rupees, score)`` for each plausible money mention, in reading order."""
    found: list[tuple[int, int, int]] = []
    for m in _AMOUNT.finditer(text):
        if _NOT_MONEY.match(text[m.end() :]):
            continue
        suffix = m["suf"]
        # A range such as "₹5-10 lakh" is a cap at its upper bound.
        value = _value(m["num2"], m["suf2"]) if m["num2"] else _value(m["num"], suffix)
        cue = bool(_CUE.search(text[max(0, m.start() - 30) : m.start()])) or bool(
            re.match(r"\s*(budget|to spend)\b", text[m.end() :], re.IGNORECASE)
        )
        strong_suffix = (m["suf2"] or suffix or "").lower() not in ("", "k", "l", "thousand")
        is_money = bool(m["cur"] or m["slash"]) or strong_suffix
        grouped = bool(re.fullmatch(r"\d{1,2}(,\d{2})*,\d{3}", m["num"]))
        compact = (suffix or m["suf2"] or "").lower() in ("l", "k", "thousand")
        if not (is_money or grouped or compact or (cue and value >= 10_000)):
            continue
        if compact and (suffix or "").lower() == "k" and not (cue or m["cur"]):
            continue
        score = 4 * cue + 2 * is_money + (value >= 50_000)
        found.append((m.start(), round(value), score))
    for m in _WORD_AMOUNT.finditer(text):
        found.append((m.start(), round(_WORDS[m["word"].lower()] * _MULT[m["suf"].lower()]), 3))
    return [(value, score) for _, value, score in sorted(found)]


def extract_budget_inr(text: str) -> int | None:
    """Best budget candidate; unit prices such as '₹499 sunscreen' lose to real budgets."""
    amounts = extract_amounts(text)
    if not amounts:
        return None
    value, score = max(amounts, key=lambda a: (a[1], a[0]))
    return value if score >= 3 or value >= 50_000 else None


def extract_revised_budget_inr(text: str) -> int | None:
    """For 'cut it from ₹10 lakh to ₹6 lakh' take the target, i.e. the last amount."""
    amounts = [v for v, _ in extract_amounts(text) if v >= 1_000]
    return amounts[-1] if amounts else None
