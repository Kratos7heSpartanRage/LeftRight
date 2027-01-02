"""Semantic extraction schema (no numeric fields) and its deterministic implementation."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.campaign import ProductCategory
from app.schemas.common import ObjectiveMode


class RawGoalExtraction(BaseModel):
    """What an LLM may tell us. Budgets, prices, predictions and creators are absent by design."""

    model_config = ConfigDict(extra="forbid")

    is_campaign_brief: bool
    product_category: ProductCategory | None = None
    brand_positioning: Literal["premium_d2c", "mass_market", "budget_value"] | None = None
    product_keywords: list[str] = Field(default_factory=list, max_length=12)
    age_band: Literal["13-17", "18-24", "25-34", "35-44", "45+"] | None = None
    persona: str | None = Field(default=None, max_length=60)
    objective: ObjectiveMode | None = None
    avoid_suspicious_engagement: bool = False
    conservative: bool = False


# "App" is left out on purpose: a study app needs students, not gadget reviewers.
CATEGORY_KEYWORDS: dict[ProductCategory, tuple[str, ...]] = {
    "beauty_skincare": (
        "sunscreen", "spf", "skincare", "skin care", "serum", "moisturizer", "moisturiser",
        "makeup", "lipstick", "cosmetic", "beauty", "haircare", "shampoo", "face wash",
        "hair oil", "kajal", "eyeliner", "foundation", "nail polish", "face cream", "body lotion",
        "face mask", "conditioner", "hair colour", "hair color", "mehendi", "perfume", "soap",
        "lip balm",
    ),
    "mens_grooming": (
        "beard", "trimmer", "shaving", "shaver", "razor", "men's grooming", "mens grooming",
        "men's face wash", "mens face wash", "face wash for men", "aftershave", "hair wax",
        "men's skincare", "mens skincare", "men's deodorant",
    ),
    "fitness_wellness": (
        "fitness", "protein", "gym", "workout", "yoga", "supplement", "wellness", "running",
        "treadmill", "multivitamin", "dumbbell", "whey", "creatine", "cycling", "sportswear",
        "zumba", "weight loss",
    ),
    "food_beverage": (
        "snack", "coffee", "tea", "beverage", "drink", "food", "chocolate", "restaurant", "juice",
        "chai", "masala", "spice", "biscuit", "cookie", "noodle", "ghee", "pickle", "papad",
        "namkeen", "sweets", "mithai", "ice cream", "cooking oil", "atta", "rice", "millet",
        "honey", "dairy", "paneer", "breakfast cereal", "cafe", "cloud kitchen", "bakery", "cake",
    ),
    "fashion_apparel": (
        "fashion", "apparel", "clothing", "sneaker", "shoes", "jewellery", "jewelry", "kurta",
        "t-shirt", "tshirt", "shirt", "saree", "sari", "kurti", "lehenga", "ethnic wear", "jeans",
        "dress", "dresses", "hoodie", "jacket", "running shoes", "sandal", "footwear", "handbag",
        "wrist watch", "watches", "sunglasses", "salwar", "dupatta", "innerwear", "sherwani",
        "wallet", "sweater", "earring",
    ),
    "home_interior": (
        "interior", "home decor", "furniture", "sofa", "mattress", "curtain", "modular kitchen",
        "home renovation", "wallpaper", "home furnishing",
        "paint", "bedsheet", "bed sheet", "cushion", "carpet", "wardrobe", "tiles", "lighting",
        "lamp", "home makeover", "dining table", "kitchenware", "cookware", "pressure cooker",
        "ceiling fan", "pillow", "mixer grinder",
    ),
    "travel_tourism": (
        "travel", "tour", "tourism", "hotel", "resort", "holiday", "flight", "homestay",
        "luggage", "suitcase", "trip", "trek", "trekking", "cruise", "backpacking", "camping",
        "visa service",
    ),
    "personal_finance": (
        "mutual fund", "insurance", "loan", "credit card", "investment", "investing", "banking",
        "stock broker", "savings account",
        "sip", "upi", "payments app", "stock trading", "demat", "trading app", "fixed deposit",
        "tax filing", "digital gold", "credit score", "pension", "personal finance",
    ),
    "parenting_family": (
        "baby", "diaper", "toddler", "parenting", "toy", "maternity", "babies",
        "pregnancy", "pregnant", "newborn", "baby food", "kids", "children", "school bag",
        "stroller",
    ),
    "tech_gadgets": (
        "smartphone", "phone", "laptop", "earbuds", "headphone", "gadget", "smartwatch",
        "smartwatches", "power bank", "gaming mouse", "keyboard", "camera", "router", "charger",
        "bluetooth speaker", "speaker", "monitor", "smart tv", "television", "drone", "printer",
    ),
    "campus_lifestyle": (
        "hostel", "campus fest", "stationery", "edtech", "backpack", "study", "exam", "tuition",
        "coaching",
    ),
    "comedy_entertainment": ("movie", "web series", "comedy show", "ott", "concert", "streaming",
        "film", "stand-up", "gaming app"),
}  # fmt: skip
_CAMPAIGN_CUES = (
    "launch", "campaign", "creator", "influencer", "promote", "promotion", "brand", "budget",
    "reach", "engagement", "marketing", "awareness", "product", "advertis", "sell",
)  # fmt: skip


def _has(text: str, *terms: str) -> bool:
    return any(re.search(rf"\b{re.escape(t)}s?\b", text) for t in terms)


def deterministic_extraction(brief: str) -> RawGoalExtraction:
    text = brief.lower()
    hits: dict[ProductCategory, list[str]] = {
        cat: [k for k in words if _has(text, k)] for cat, words in CATEGORY_KEYWORDS.items()
    }

    def strength(cat: ProductCategory) -> tuple[int, bool, int]:
        """Most words first. On a tie the product beats the student audience, then the one
        named first wins: a brief says what it sells before whom it is for."""
        first = min((text.find(k) for k in hits[cat]), default=len(text))
        return len(hits[cat]), cat != "campus_lifestyle", -first

    category = max(hits, key=strength)
    keywords = hits[category]
    found = bool(keywords)

    wants_reach = _has(text, "reach", "awareness", "view", "visibility")
    wants_eng = _has(text, "engagement", "engage", "interaction", "like", "comment")
    objective: ObjectiveMode | None = None
    if _has(text, "buzz", "trending", "viral", "ride the trend", "riding trend"):
        objective = "trend_focused"
    elif wants_reach and wants_eng:
        objective = "balanced"
    elif wants_reach:
        objective = "max_reach"
    elif wants_eng and not re.search(r"(suspicious|fake|inflated)\s+engagement", text):
        objective = "max_engagement"

    college = _has(text, "college", "student", "campus", "university")
    young = _has(text, "young", "youth", "gen z", "genz", "teen")
    return RawGoalExtraction(
        is_campaign_brief=found or any(c in text for c in _CAMPAIGN_CUES),
        product_category=category if found else None,
        brand_positioning="premium_d2c"
        if _has(text, "premium", "luxury")
        else "budget_value"
        if _has(text, "affordable", "low-cost", "cheap", "value for money")
        else None,
        product_keywords=keywords,
        age_band="18-24" if college or young else None,
        persona="college_students" if college else "young_consumers" if young else None,
        objective=objective,
        avoid_suspicious_engagement=_has(
            text, "suspicious", "fake", "bot", "inflated", "inauthentic"
        ),
        conservative=_has(text, "conservative", "low risk", "low-risk", "safe bet", "play it safe"),
    )
