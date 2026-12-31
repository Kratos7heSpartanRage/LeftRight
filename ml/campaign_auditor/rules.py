"""Deterministic brand-safety filter and strictly non-accusatory wording helpers.

CRITICAL ETHICS RULE (docs/MEMBER_3_GUIDE.md & Official EnCode 2027 PDF):
All warnings and evidence frame anomalies strictly as statistical patterns warranting
manual review prior to contracting — NEVER as accusations of fraud or bot purchasing.
"""

from __future__ import annotations

import re
from functools import lru_cache

from .schemas import AnomalyIndicator, AnomalySeverity

PUBLIC_LIMITATIONS_NOTE = (
    "Derived solely from public post counts; does not constitute proof of inauthentic activity."
)

# Enforced by unit tests across all generated evidence & warning strings.
FORBIDDEN_ACCUSATORY_TERMS: tuple[str, ...] = (
    "fraud",
    "fraudulent",
    "fake",
    "bot",
    "bots",
    "scam",
    "bought followers",
    "purchased followers",
    "cheating",
    "manipulated",
    "dishonest",
)

# Deterministic high-risk brand-safety phrases (word-boundary matched, lowercase).
DEFAULT_SAFETY_KEYWORDS: tuple[str, ...] = (
    "betting app",
    "online gambling",
    "casino",
    "crypto pump",
    "guaranteed returns",
    "miracle cure",
    "prescription steroid",
    "illegal drugs",
    "illegal betting",
    "illegal stream",
    "illegal download",
    "illegal steroid",
    "hate speech",
    "nsfw",
    "adult only",
    "tobacco promotion",
    "vape giveaway",
)

_METRIC_LABELS: dict[str, tuple[str, str]] = {
    "engagement_per_view": ("Engagement-per-view", "pct"),
    "comment_to_like_ratio": ("Comment-to-like ratio", "pct"),
    "view_spike_cv": ("View dispersion (CV)", "num"),
    "views_to_followers_ratio": ("Views-to-followers ratio", "num"),
}


@lru_cache(maxsize=8192)
def _matched_terms(lowered: str, terms: tuple[str, ...]) -> tuple[str, ...]:
    """Cached because every brief re-checks the same creators against the same terms."""
    return tuple(t for t in terms if re.search(r"\b" + re.escape(t.lower()) + r"\b", lowered))


def check_brand_safety(
    sample_text: str,
    custom_blocklist: tuple[str, ...] | None = None,
) -> tuple[bool, list[str]]:
    """Run deterministic keyword safety check on creator public text.

    Returns ``(safety_pass, matched_terms)``.
    """
    if not sample_text:
        return True, []
    terms = custom_blocklist if custom_blocklist is not None else DEFAULT_SAFETY_KEYWORDS
    matched = list(_matched_terms(sample_text.lower(), tuple(terms)))
    return (len(matched) == 0), matched


def _fmt_metric_value(value: float, fmt: str) -> str:
    if fmt == "pct":
        return f"{value * 100:.2f}%"
    return f"{value:.2f}"


def build_evidence_and_warnings(
    *,
    tier: str,
    brand_fit_score: float,
    brand_fit_method: str,
    anomaly_severity: AnomalySeverity,
    anomaly_indicators: list[AnomalyIndicator],
    safety_pass: bool,
    matched_safety_terms: list[str],
    sample_posts_used: int,
) -> tuple[list[str], list[str]]:
    """Produce factual, strictly non-accusatory evidence & warning bullets."""
    evidence: list[str] = []
    warnings: list[str] = []

    fit_desc = (
        "strong semantic alignment"
        if brand_fit_score >= 0.80
        else "moderate alignment"
        if brand_fit_score >= 0.65
        else "limited topical alignment"
    )
    method_label = (
        "cosine similarity" if brand_fit_method == "minilm_cosine" else "lexical relevance score"
    )
    evidence.append(
        f"Recent public content shows {fit_desc} with the campaign brief "
        f"({method_label} {brand_fit_score:.2f})."
    )

    notable = [ind for ind in anomaly_indicators if abs(ind.z_score) >= 2.0]
    notable.sort(key=lambda x: abs(x.z_score), reverse=True)
    if notable:
        parts = []
        for ind in notable[:2]:
            label, fmt = _METRIC_LABELS.get(ind.metric, (ind.metric, "num"))
            direction = "above" if ind.z_score > 0 else "below"
            parts.append(
                f"{label} ({_fmt_metric_value(ind.observed, fmt)}) is {direction} "
                f"the {tier} peer median ({_fmt_metric_value(ind.tier_median, fmt)}, "
                f"z={ind.z_score:+.1f})"
            )
        evidence.append("; ".join(parts) + "; manual review recommended prior to contracting.")
    else:
        evidence.append(
            f"Observed engagement and dispersion metrics sit within normal {tier} peer bands."
        )

    if not safety_pass:
        joined = ", ".join(matched_safety_terms)
        evidence.append(
            f"Deterministic safety screen flagged policy-sensitive phrase(s): {joined}."
        )
        warnings.append(
            f"Excluded by brand-safety policy gate (matched: {joined}); "
            "manual compliance review required."
        )

    if anomaly_severity == "high":
        warnings.append(
            "Elevated statistical engagement anomaly indicator — excluded under active "
            "reliability guardrail pending manual review."
        )
    elif anomaly_severity == "medium":
        warnings.append(
            "Moderate statistical metric deviation vs. peer tier — "
            "verify audience fit before contracting."
        )

    if 0 < sample_posts_used < 5:
        warnings.append(
            f"Limited history ({sample_posts_used} post(s)); "
            "reliability estimate carries wider uncertainty."
        )

    return evidence, warnings


def assert_non_accusatory(texts: list[str]) -> None:
    """Raise ValueError if any generated string contains accusatory wording."""
    for text in texts:
        lowered = text.lower()
        for term in FORBIDDEN_ACCUSATORY_TERMS:
            pattern = r"\b" + re.escape(term) + r"\b"
            if re.search(pattern, lowered):
                raise ValueError(f"Accusatory term '{term}' detected in auditor output: {text!r}")
