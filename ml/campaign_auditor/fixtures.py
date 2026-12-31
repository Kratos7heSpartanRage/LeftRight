"""Simulated 12-creator benchmark fixtures aligned with docs/MATHEMATICAL_SPECS.md.

Explicitly fictional, pseudonymized creator profiles used solely for unit testing,
local UI development, and verifying Contract B before real Parquets arrive.
"""

from __future__ import annotations

from .schemas import CreatorAuditInput

SIMULATED_SUNSCREEN_BRIEF = (
    "We are launching a premium invisible gel sunscreen with SPF 50 PA++++ for college "
    "students in India. Focus on skincare, UV protection, and lightweight daily routines."
)

SIMULATED_KEYWORDS: tuple[str, ...] = (
    "sunscreen",
    "spf",
    "uv protection",
    "skincare",
    "gel sunscreen",
    "dermatology",
)


def get_simulated_12_creators() -> list[CreatorAuditInput]:
    """Return the 12 simulated pseudonymous Indian creator profiles."""
    return [
        CreatorAuditInput(
            creator_id="cr_in_001",
            tier="micro",
            display_alias="Campus Skincare Diary",
            primary_topic_slug="invisible_gel_sunscreen",
            sample_text=(
                "Daily gel sunscreen review SPF 50 for oily skin "
                "college hostel routine UV protection"
            ),
            sample_posts_used=28,
            engagement_per_view=0.068,
            comment_to_like_ratio=0.024,
            view_spike_cv=0.58,
            views_to_followers_ratio=0.42,
        ),
        CreatorAuditInput(
            creator_id="cr_in_002",
            tier="micro",
            display_alias="Minimalist Glow Lab",
            primary_topic_slug="skincare_routine_india",
            sample_text=(
                "Morning skincare routine humid Indian weather matte "
                "sunscreen gel no white cast SPF"
            ),
            sample_posts_used=32,
            engagement_per_view=0.071,
            comment_to_like_ratio=0.026,
            view_spike_cv=0.54,
            views_to_followers_ratio=0.46,
        ),
        CreatorAuditInput(
            creator_id="cr_in_003",
            tier="mid_tier",
            display_alias="Budget Beauty Check",
            primary_topic_slug="college_skincare",
            sample_text=(
                "Best sunscreen for Indian college students sweat resistant "
                "UV protection tested outdoors"
            ),
            sample_posts_used=40,
            engagement_per_view=0.064,
            comment_to_like_ratio=0.022,
            view_spike_cv=0.61,
            views_to_followers_ratio=0.39,
        ),
        CreatorAuditInput(
            creator_id="cr_in_004",
            tier="nano",
            display_alias="Hostel Grooming Notes",
            primary_topic_slug="mens_grooming_spf",
            sample_text=(
                "Men skincare basics gel sunscreen SPF 50 college campus quick morning routine"
            ),
            sample_posts_used=18,
            engagement_per_view=0.073,
            comment_to_like_ratio=0.025,
            view_spike_cv=0.65,
            views_to_followers_ratio=0.49,
        ),
        CreatorAuditInput(
            creator_id="cr_in_005",
            tier="mid_tier",
            display_alias="Dermatology Educator",
            primary_topic_slug="spf_pa_testing",
            sample_text=(
                "Dermatology breakdown SPF 50 PA++++ UV filters gel sunscreen "
                "photostability skincare science"
            ),
            sample_posts_used=45,
            engagement_per_view=0.066,
            comment_to_like_ratio=0.027,
            view_spike_cv=0.49,
            views_to_followers_ratio=0.44,
        ),
        # KEY DISAGREEMENT CASE: strong skincare fit + hot trend, but severe statistical anomaly!
        CreatorAuditInput(
            creator_id="cr_in_006",
            tier="macro",
            display_alias="Viral Beauty Macro (Flag)",
            primary_topic_slug="invisible_gel_sunscreen",
            sample_text=(
                "Viral invisible gel sunscreen SPF skincare haul glow routine "
                "trending UV protection"
            ),
            sample_posts_used=30,
            engagement_per_view=0.195,
            comment_to_like_ratio=0.0018,
            view_spike_cv=2.45,
            views_to_followers_ratio=1.85,
        ),
        # Economic trade-off case: high reach comedy macro, eligible if fit clears threshold.
        CreatorAuditInput(
            creator_id="cr_in_007",
            tier="macro",
            display_alias="Campus Comedy Macro",
            primary_topic_slug="campus_lifestyle",
            sample_text=(
                "College hostel comedy sketch Indian summer heat sunscreen relatable student life"
            ),
            sample_posts_used=50,
            engagement_per_view=0.051,
            comment_to_like_ratio=0.019,
            view_spike_cv=0.71,
            views_to_followers_ratio=0.36,
        ),
        # Low brand-fit beauty adjacent lifestyle macro.
        CreatorAuditInput(
            creator_id="cr_in_008",
            tier="macro",
            display_alias="Luxury Fashion Vlogs",
            primary_topic_slug="airport_fashion",
            sample_text=(
                "Designer handbag unboxing airport fashion vlog Milan trip luxury wardrobe haul"
            ),
            sample_posts_used=35,
            engagement_per_view=0.049,
            comment_to_like_ratio=0.018,
            view_spike_cv=0.69,
            views_to_followers_ratio=0.34,
        ),
        CreatorAuditInput(
            creator_id="cr_in_009",
            tier="micro",
            display_alias="Outdoor Fitness Runner",
            primary_topic_slug="sweatproof_sunscreen",
            sample_text=(
                "Morning run UV protection sweatproof gel sunscreen skincare "
                "routine for Indian athletes"
            ),
            sample_posts_used=26,
            engagement_per_view=0.062,
            comment_to_like_ratio=0.023,
            view_spike_cv=0.60,
            views_to_followers_ratio=0.41,
        ),
        # Off-topic gaming/tech creator (low brand fit).
        CreatorAuditInput(
            creator_id="cr_in_010",
            tier="macro",
            display_alias="PC Hardware Benchmarks",
            primary_topic_slug="gpu_benchmarks",
            sample_text=(
                "RTX graphics card benchmark overclocking gaming laptop "
                "thermal test motherboard review"
            ),
            sample_posts_used=42,
            engagement_per_view=0.053,
            comment_to_like_ratio=0.021,
            view_spike_cv=0.64,
            views_to_followers_ratio=0.38,
        ),
        CreatorAuditInput(
            creator_id="cr_in_011",
            tier="nano",
            display_alias="Dorm Room Skincare",
            primary_topic_slug="student_skincare_budget",
            sample_text=(
                "Affordable college skincare routine lightweight sunscreen gel acne safe SPF"
            ),
            sample_posts_used=16,
            engagement_per_view=0.069,
            comment_to_like_ratio=0.024,
            view_spike_cv=0.63,
            views_to_followers_ratio=0.43,
        ),
        # Thin history + mild dispersion deviation.
        CreatorAuditInput(
            creator_id="cr_in_012",
            tier="micro",
            display_alias="New Grooming Vlogs",
            primary_topic_slug="mens_grooming_spf",
            sample_text="Quick grooming sunscreen skincare test trying SPF products",
            sample_posts_used=3,
            engagement_per_view=0.098,
            comment_to_like_ratio=0.009,
            view_spike_cv=1.42,
            views_to_followers_ratio=0.72,
        ),
    ]
