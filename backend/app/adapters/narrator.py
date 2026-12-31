"""Grounded LLM Narrator with post-generation numeric regex verifier (Member 3).

Strict One-Way Numerical Firewall (docs/ARCHITECTURE.md §5):
- Receives ONLY the serialized deterministic ``DecisionEvidence`` / plan JSON from
  the HiGHS MILP solver — zero raw free-text guesses, zero PII.
- Extracts every rupee amount, compact magnitude (K/M/L/Cr), percentage, and count
  from the generated prose and verifies each matches a number present in the source
  solver payload (within rounding tolerance for compact display units).
- Any mismatch, timeout, HTTP 429, or missing API key falls back immediately to a
  crisp deterministic template summary.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

# Matches: ₹9,97,850 | Rs. 10 lakh | ₹6L | 1.69M | 83.3K | 99.78% | 13
_NUMBER_TOKEN_RE = re.compile(
    r"(?P<currency>₹|rs\.?|inr)?\s*"
    r"(?P<sign>[+-])?\s*"
    r"(?P<num>\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"\s*(?P<suffix>crore|cr|lakh|lac|l|million|m|k|%)?\b",
    re.IGNORECASE,
)

# Ignore harmless structural ordinals/identifiers like "v1", "v2", "CR-05", "P10", "P90".
_IGNORED_PREFIX_RE = re.compile(r"(?:cr[-_]|pln[-_]|cmp[-_]|v|p)\s*$", re.IGNORECASE)

_MULTIPLIERS: dict[str, float] = {
    "k": 1_000.0,
    "l": 100_000.0,
    "lac": 100_000.0,
    "lakh": 100_000.0,
    "m": 1_000_000.0,
    "million": 1_000_000.0,
    "cr": 10_000_000.0,
    "crore": 10_000_000.0,
}


@dataclass(frozen=True)
class NarrativeResult:
    """Output matching Operation 6's ``narrative`` object in docs/API_CONTRACTS.md."""

    narrator_model: str
    grounding_verified: bool
    executive_summary: str
    rejected_numbers: tuple[str, ...] = ()
    fallback_reason: str | None = None


def format_inr(amount: float | int) -> str:
    """Format a rupee value using standard Indian grouping (e.g., ₹9,97,850)."""
    rounded = round(float(amount))
    neg = rounded < 0
    s = str(abs(rounded))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return f"{'-' if neg else ''}₹{s}"


def format_compact(value: float | int) -> str:
    """Format views/engagement concisely (e.g., 1.69M, 116.5K, 850)."""
    val = float(value)
    abs_val = abs(val)
    if abs_val >= 1_000_000:
        return f"{val / 1_000_000:.2f}M"
    if abs_val >= 1_000:
        return f"{val / 1_000:.1f}K"
    return f"{round(val)}"


def collect_allowed_numbers(payload: Any) -> set[float]:
    """Recursively collect every finite numeric value from the solver JSON payload."""
    allowed: set[float] = set()

    def _walk(node: Any) -> None:
        if isinstance(node, bool) or node is None:
            return
        if isinstance(node, (int, float)):
            val = float(node)
            if math.isfinite(val):
                allowed.add(val)
                allowed.add(abs(val))
        elif isinstance(node, dict):
            for v in node.values():
                _walk(v)
        elif isinstance(node, (list, tuple)):
            for item in node:
                _walk(item)

    _walk(payload)
    return allowed


def _matches_any_allowed(value: float, allowed: set[float], *, scaled: bool) -> bool:
    """Check if ``value`` matches any source solver value within strict display tolerance."""
    abs_target = abs(value)
    for ref in allowed:
        abs_ref = abs(ref)
        if abs_target == abs_ref:
            return True
        # Allow tight 2-decimal rounding only unless scaled to compact K/M/L display units.
        tol = max(abs_ref * 0.006, 0.05) if scaled else (0.06 if abs_ref >= 10 else 0.015)
        if abs(abs_target - abs_ref) <= tol:
            return True
        # Handle percentages stored as fractions (0.9978) vs display (99.78%).
        if abs_ref <= 1.0 and abs(abs_target - abs_ref * 100.0) <= 0.15:
            return True
    return False


def verify_numeric_grounding(text: str, solver_payload: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify every numeric token in ``text`` exists in ``solver_payload``.

    Returns ``(is_grounded, unverified_tokens)``.
    """
    allowed = collect_allowed_numbers(solver_payload)
    unverified: list[str] = []

    for match in _NUMBER_TOKEN_RE.finditer(text):
        raw_token = match.group(0).strip()
        prefix = text[max(0, match.start() - 5) : match.start()]
        if _IGNORED_PREFIX_RE.search(prefix):
            continue
        # Skip single-token embedded digits inside IDs like "cr_in_005" or "2026-12-29".
        after = text[match.end() : match.end() + 1]
        if (
            prefix.endswith("_")
            or after == "_"
            or (prefix.endswith("-") and match.group("suffix") is None)
        ):
            continue

        num_str = match.group("num").replace(",", "")
        try:
            num = float(num_str)
        except ValueError:
            continue

        suffix = (match.group("suffix") or "").lower()
        # Avoid false positives on standalone "L" inside regular words (word boundary handles most).
        scaled = suffix in _MULTIPLIERS
        value = num * _MULTIPLIERS[suffix] if scaled else num

        if not _matches_any_allowed(value, allowed, scaled=scaled):
            unverified.append(raw_token)

    return (len(unverified) == 0), unverified


def render_template_summary(solver_payload: dict[str, Any]) -> str:
    """Deterministic zero-hallucination summary rendered strictly from solver fields."""
    summary = solver_payload.get("summary", {})
    spend = summary.get("total_spend_inr", 0)
    util = summary.get("budget_utilization_pct", 0.0)
    creators = summary.get("creators_selected", 0)
    posts = summary.get("total_posts", 0)
    views = summary.get("expected_views", {})
    eng = summary.get("expected_engagement", {})

    v_low, v_med, v_high = views.get("low", 0), views.get("median", 0), views.get("high", 0)
    e_low, e_med, e_high = eng.get("low", 0), eng.get("median", 0), eng.get("high", 0)

    parts = [
        f"Allocated {format_inr(spend)} ({util:.2f}% of budget) across {creators} vetted "
        f"creators and {posts} posts, projecting {format_compact(v_low)}–{format_compact(v_high)} "
        f"views ({format_compact(v_med)} median) and "
        f"{format_compact(e_low)}–{format_compact(e_high)} "
        f"engagements ({format_compact(e_med)} median)."
    ]

    exclusions = solver_payload.get("exclusions", [])
    guardrail_count = sum(1 for ex in exclusions if ex.get("exclusion_type") == "guardrail")
    if guardrail_count:
        parts.append(
            f"{guardrail_count} creator(s) were filtered by reliability, "
            "brand-fit, or safety guardrails."
        )
    return " ".join(parts)


class GroundedNarrator:
    """Calls an LLM strictly on serialized solver JSON and enforces numeric grounding."""

    def __init__(
        self,
        *,
        model_name: str = "gemini-helium",
        api_key: str | None = None,
        llm_fn: Callable[[str], str] | None = None,
    ) -> None:
        self.model_name = model_name
        self.api_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY")
        self._llm_fn = llm_fn

    def _build_prompt(self, solver_payload: dict[str, Any]) -> str:
        serialized = json.dumps(solver_payload, ensure_ascii=False, indent=2)
        return (
            "You are the read-only narrator for LeftRight.\n"
            "Write ONE concise executive summary (2-3 sentences) explaining the "
            "campaign plan below.\n"
            "STRICT RULES:\n"
            "1. Use ONLY numbers that appear verbatim in the JSON "
            "(or exact K/M/L rounded equivalents).\n"
            "2. Do NOT invent new prices, views, percentages, creator counts, or predictions.\n"
            "3. Never accuse flagged creators of fraud or bots; "
            "frame flags strictly for manual review.\n\n"
            f"<solver_evidence_json>\n{serialized}\n</solver_evidence_json>"
        )

    def _call_gemini(self, prompt: str) -> str:
        from google import genai  # Lazy import so unit tests stay lightweight.

        client = genai.Client(api_key=self.api_key)
        response = client.models.generate_content(
            model=self.model_name,
            contents=prompt,
        )
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise RuntimeError("Empty response from Gemini narrator.")
        return text

    def narrate(self, solver_payload: dict[str, Any]) -> NarrativeResult:
        """Generate and numerically verify an executive summary from solver evidence."""
        template_text = render_template_summary(solver_payload)

        if self._llm_fn is None and not self.api_key:
            return NarrativeResult(
                narrator_model="template_fallback",
                grounding_verified=True,
                executive_summary=template_text,
                fallback_reason="missing_api_key",
            )

        prompt = self._build_prompt(solver_payload)
        try:
            prose = self._llm_fn(prompt) if self._llm_fn is not None else self._call_gemini(prompt)
            prose = prose.strip()
        except Exception as exc:
            return NarrativeResult(
                narrator_model="template_fallback",
                grounding_verified=False,
                executive_summary=template_text,
                fallback_reason=f"llm_error:{type(exc).__name__}",
            )

        ok, rejected = verify_numeric_grounding(prose, solver_payload)
        if not ok:
            return NarrativeResult(
                narrator_model="template_fallback",
                grounding_verified=False,
                executive_summary=template_text,
                rejected_numbers=tuple(rejected),
                fallback_reason="numeric_grounding_failed",
            )

        return NarrativeResult(
            narrator_model=self.model_name,
            grounding_verified=True,
            executive_summary=prose,
        )
