"""Canonical topic catalog (twelve verticals) with Wikimedia proxies and match keywords."""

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
    # Added so home, food, fashion, travel, money and family briefs have creators of their own.
    Topic("home_interior", "home_interior", "Interior_design", (), 0.05),
    Topic(
        "home_makeover", "home_interior", "Do_it_yourself", ("makeover", "renovation", "diy"), 0.05
    ),
    Topic("home_decor", "home_interior", "Furniture", ("decor", "furniture"), 0.05),
    Topic(
        "modular_kitchen", "home_interior", "Kitchen", ("modular kitchen", "kitchen design"), 0.05
    ),
    Topic("food_beverage", "food_beverage", "Indian_cuisine", (), 0.05),
    Topic("home_recipes", "food_beverage", "Recipe", ("recipe",), 0.05),
    Topic("street_food_tours", "food_beverage", "Street_food", ("street food", "food vlog"), 0.05),
    Topic("coffee_and_tea", "food_beverage", "Coffee", ("coffee", "chai"), 0.05),
    Topic("fashion_apparel", "fashion_apparel", "Clothing", (), 0.05),
    Topic("ethnic_wear", "fashion_apparel", "Sari", ("saree", "kurti", "lehenga"), 0.05),
    Topic("sneakers_streetwear", "fashion_apparel", "Sneakers", ("sneaker", "shoes"), 0.05),
    Topic("travel_tourism", "travel_tourism", "Tourism_in_India", (), 0.05),
    Topic(
        "hill_station_trips",
        "travel_tourism",
        "Hill_station",
        ("manali", "shimla", "hill station", "trek"),
        0.05,
    ),
    Topic("hotel_stays", "travel_tourism", "Hotel", ("hotel", "resort"), 0.05),
    Topic("personal_finance", "personal_finance", "Personal_finance", (), 0.05),
    Topic("mutual_funds_sip", "personal_finance", "Mutual_fund", ("mutual fund", "sip"), 0.05),
    Topic("cards_and_credit", "personal_finance", "Credit_card", ("credit card", "loan"), 0.05),
    Topic("insurance_cover", "personal_finance", "Insurance", ("insurance",), 0.05),
    Topic("parenting_family", "parenting_family", "Parenting", (), 0.05),
    Topic("baby_care", "parenting_family", "Infant", ("baby", "newborn"), 0.05),
    Topic("pregnancy_care", "parenting_family", "Pregnancy", ("pregnancy", "pregnant"), 0.05),
)
# The kinds of creator in the pool, in the words used to look for them.
CREATOR_KINDS: dict[str, str] = {
    "campus_lifestyle": "campus life and student creators",
    "tech_gadgets": "tech and gadget creators",
    "fitness_wellness": "fitness and workout creators",
    "beauty_skincare": "skincare and beauty creators",
    "mens_grooming": "men's grooming and style creators",
    "comedy_entertainment": "comedy and entertainment creators",
    "home_interior": "home and interior design creators",
    "food_beverage": "food and recipe creators",
    "fashion_apparel": "fashion and clothing creators",
    "travel_tourism": "travel and trip creators",
    "personal_finance": "money and investing creators",
    "parenting_family": "parenting and family creators",
}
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
