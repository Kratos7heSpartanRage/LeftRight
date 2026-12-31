"""Canonical topic catalog (six verticals) with Wikimedia proxies and match keywords."""

from __future__ import annotations

from typing import NamedTuple


class Topic(NamedTuple):
    slug: str
    category: str
    article: str | None  # en.wikipedia article used as a CC0 attention proxy
    keywords: tuple[str, ...]
    demo_growth: float  # Target 4-week growth for the simulated demo series only


B, C, F, G, Y, T = (
    "beauty_skincare",
    "campus_lifestyle",
    "fitness_wellness",
    "mens_grooming",
    "comedy_entertainment",
    "tech_gadgets",
)
TOPICS: tuple[Topic, ...] = (
    # Vertical-level topics: the slugs Member 1's collector assigns to creators.
    Topic(B, B, "Skin_care", (), 0.18),
    Topic(C, C, "Hostel", (), 0.11),
    Topic(F, F, "Physical_fitness", (), 0.08),
    Topic(G, G, "Shaving", (), 0.09),
    Topic(Y, Y, "Stand-up_comedy", (), 0.03),
    Topic(T, T, "Smartphone", (), 0.02),
    # Fine-grained topics.
    Topic("invisible_gel_sunscreen", B, "Sunscreen", ("gel sunscreen", "white cast"), 0.27),
    Topic("spf_pa_testing", B, "Sun_protection_factor", ("spf", "pa++++", "sunscreen"), 0.26),
    Topic("skincare_routine_india", B, "Skin_care", ("skincare routine", "skin care"), 0.22),
    Topic("college_skincare", B, "Acne", ("acne", "pimple", "oily skin"), 0.19),
    Topic("student_skincare_budget", B, "Moisturizer", ("moisturizer", "budget skincare"), 0.065),
    Topic("bridal_makeup", B, "Cosmetics", ("bridal", "makeup"), 0.05),
    Topic("haircare_science", B, "Hair_care", ("hair fall", "haircare", "hair care"), 0.07),
    Topic("airport_fashion", B, "Fashion", ("fashion", "outfit"), 0.04),
    Topic("study_routines", C, "Study_skills", ("study", "exam"), 0.02),
    Topic("campus_food", C, "Street_food", ("canteen", "street food"), 0.03),
    Topic("sweatproof_sunscreen", F, "Running", ("running", "marathon"), 0.175),
    Topic("home_workout", F, "Bodyweight_exercise", ("home workout",), 0.06),
    Topic("yoga_routine", F, "Yoga", ("yoga",), 0.05),
    Topic("protein_diet", F, "Protein_(nutrient)", ("protein", "diet"), 0.09),
    Topic("mens_grooming_spf", G, "Personal_grooming", ("grooming", "face wash"), 0.16),
    Topic("mens_skincare", G, "Beard", ("beard",), 0.12),
    Topic("mens_fashion", G, "Streetwear", ("mens fashion", "men's fashion"), 0.01),
    Topic("comedy_sketch", Y, "Sketch_comedy", ("comedy", "sketch", "funny"), 0.02),
    Topic("gpu_benchmarks", T, "Graphics_processing_unit", ("gpu", "graphics card"), 0.02),
    Topic("budget_smartphones", T, "Android_(operating_system)", ("smartphone", "phone"), 0.04),
    Topic("student_laptops", T, "Laptop", ("laptop",), 0.06),
    Topic("budget_audio", T, "Headphones", ("earbuds", "headphone"), 0.03),
)
TOPIC_BY_SLUG = {t.slug: t for t in TOPICS}


def match_topic(category: str, text: str) -> str:
    """Pick the creator's most-mentioned topic in its vertical, else the vertical itself."""
    lowered = text.lower()
    best, best_hits = category, 0
    for t in TOPICS:
        if t.category != category or not t.keywords:
            continue
        hits = sum(lowered.count(k) for k in t.keywords)
        if hits > best_hits:
            best, best_hits = t.slug, hits
    return best
