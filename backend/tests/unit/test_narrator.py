"""Unit tests for GroundedNarrator and post-generation numeric regex verifier."""

from __future__ import annotations

from backend.app.adapters.narrator import (
    GroundedNarrator,
    render_template_summary,
    verify_numeric_grounding,
)


def _sample_solver_payload() -> dict:
    return {
        "plan_id": "pln_01JG4Y2A8C91K",
        "summary": {
            "budget_inr": 1000000,
            "total_spend_inr": 997850,
            "unspent_inr": 2150,
            "budget_utilization_pct": 99.78,
            "creators_selected": 7,
            "total_posts": 13,
            "expected_views": {"low": 1274040, "median": 1689560, "high": 2207720},
            "expected_engagement": {"low": 83288, "median": 116532, "high": 157920},
            "estimated_cpm_inr": 590.6,
            "estimated_cpe_inr": 8.56,
        },
        "exclusions": [
            {"creator_id": "cr_in_006", "exclusion_type": "guardrail"},
            {"creator_id": "cr_in_007", "exclusion_type": "economic_tradeoff"},
        ],
    }


def test_accepts_grounded_indian_currency_and_compact_numbers() -> None:
    payload = _sample_solver_payload()
    prose = (
        "Allocated ₹9,97,850 (99.78% of the ₹10 lakh budget) across 7 creators and 13 posts, "
        "projecting 1.27M–2.21M views (1.69M median) and 83.3K–157.9K engagements "
        "(116.5K median) at ₹590.60 CPM and ₹8.56 CPE."
    )
    ok, bad = verify_numeric_grounding(prose, payload)
    assert ok is True
    assert bad == []


def test_rejects_fabricated_rupee_views_and_counts() -> None:
    payload = _sample_solver_payload()
    hallucinated = (
        "Allocated ₹9,50,000 across 9 creators, projecting 2.4M views and 12% higher ROI."
    )
    narrator = GroundedNarrator(llm_fn=lambda _prompt: hallucinated)
    result = narrator.narrate(payload)

    assert result.grounding_verified is False
    assert result.narrator_model == "template_fallback"
    assert result.fallback_reason == "numeric_grounding_failed"
    assert len(result.rejected_numbers) >= 3
    # Fallback template itself must match exact solver numbers.
    assert "₹9,97,850" in result.executive_summary
    assert "7 vetted creators" in result.executive_summary


def test_template_fallback_on_llm_error_and_missing_key() -> None:
    payload = _sample_solver_payload()

    def _boom(_prompt: str) -> str:
        raise TimeoutError("HTTP 429")

    err_result = GroundedNarrator(llm_fn=_boom).narrate(payload)
    assert err_result.narrator_model == "template_fallback"
    assert err_result.grounding_verified is False
    assert "TimeoutError" in (err_result.fallback_reason or "")

    no_key_result = GroundedNarrator(api_key="").narrate(payload)
    assert no_key_result.narrator_model == "template_fallback"
    assert no_key_result.fallback_reason == "missing_api_key"
    assert no_key_result.executive_summary == render_template_summary(payload)
