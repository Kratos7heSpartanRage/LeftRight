"""Simulated creator pool (12 kinds, 5+ each). Fictional data, always labelled as simulated.

``cr_in_001``-``cr_in_012`` follow the worked example in docs/MATHEMATICAL_SPECS.md.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.services.trend_scout.topics import CREATOR_KINDS, TOPIC_BY_SLUG

MOCK_MODEL_VERSION = "mock_intel_v1"
MOCK_AUDITOR_VERSION = "mock_auditor_v1"


@dataclass(frozen=True)
class MockCreator:
    creator_id: str
    alias: str
    category: str
    topic: str
    price: int  # Regime A first-post price; followers are derived from it.
    views: tuple[int, int, int]
    eng: tuple[int, int, int]
    fit: float
    reliability: float
    severity: str = "low"
    safety: bool = True
    posts: int = 30

    @property
    def followers(self) -> int:
        return round(float((self.price / 65.0) ** (1 / 0.62)))


def _m(num: int, *args: Any, **kw: Any) -> MockCreator:
    return MockCreator(f"cr_in_{num:03d}", *args, **kw)


B, C, F, G, Y, T = (
    "beauty_skincare",
    "campus_lifestyle",
    "fitness_wellness",
    "mens_grooming",
    "comedy_entertainment",
    "tech_gadgets",
)
MOCK_CREATORS: tuple[MockCreator, ...] = (
    _m(1, "Campus Skincare Diary", B, "invisible_gel_sunscreen", 50_000,
       (65_520, 87_180, 114_610), (4_607, 6_484, 8_905), 0.89, 0.90, posts=28),
    _m(2, "Minimalist Glow Lab", B, "skincare_routine_india", 78_000,
       (99_300, 132_700, 174_450), (7_105, 9_910, 13_390), 0.93, 0.94, posts=32),
    _m(3, "Budget Beauty Check", B, "college_skincare", 108_000,
       (134_200, 178_000, 232_600), (8_560, 11_970, 16_205), 0.91, 0.92, posts=40),
    _m(4, "Hostel Grooming Notes", G, "mens_grooming_spf", 33_000,
       (41_200, 56_300, 74_750), (2_990, 4_255, 5_920), 0.84, 0.89, posts=18),
    _m(5, "Dermatology Educator", B, "spf_pa_testing", 165_000,
       (184_900, 236_500, 296_700), (11_352, 15_652, 20_640), 0.96, 0.97, posts=45),
    _m(6, "Viral Beauty Macro (Flag)", B, "invisible_gel_sunscreen", 262_000,
       (210_000, 420_000, 890_000), (9_000, 25_000, 61_000), 0.84, 0.42, "high"),
    _m(7, "Campus Comedy Macro", C, "campus_lifestyle", 220_000,
       (285_000, 390_000, 520_000), (9_300, 13_500, 18_900), 0.74, 0.88, posts=50),
    _m(8, "Luxury Fashion Vlogs", B, "airport_fashion", 280_000,
       (240_000, 330_000, 445_000), (8_100, 11_800, 16_500), 0.62, 0.86, posts=35),
    _m(9, "Outdoor Fitness Runner", F, "sweatproof_sunscreen", 69_000,
       (85_600, 113_400, 149_750), (5_470, 7_640, 10_375), 0.85, 0.91, posts=26),
    _m(10, "PC Hardware Benchmarks", T, "gpu_benchmarks", 230_000,
       (165_000, 220_000, 290_000), (6_700, 9_300, 12_700), 0.28, 0.91, posts=42),
    _m(11, "Dorm Room Skincare", B, "student_skincare_budget", 42_000,
       (52_600, 81_400, 122_000), (3_120, 4_710, 7_050), 0.82, 0.84, posts=16),
    _m(12, "New Grooming Vlogs", G, "mens_grooming_spf", 58_000,
       (38_000, 82_000, 176_000), (2_100, 5_400, 12_800), 0.76, 0.68, "medium", posts=3),
    _m(13, "Monsoon Skin Notes", B, "skincare_routine_india", 61_000,
       (52_000, 74_000, 104_000), (3_000, 4_500, 6_600), 0.80, 0.86),
    _m(14, "Bridal Makeup Studio", B, "bridal_makeup", 95_000,
       (70_000, 101_000, 146_000), (3_900, 5_900, 8_800), 0.66, 0.90),
    _m(15, "Haircare Chemistry", B, "haircare_science", 72_000,
       (55_000, 78_000, 110_000), (3_300, 4_900, 7_200), 0.72, 0.93),
    _m(16, "Hostel Life Weekly", C, "campus_lifestyle", 47_000,
       (36_000, 55_000, 84_000), (1_900, 3_000, 4_700), 0.71, 0.83),
    _m(17, "First Year Diaries", C, "campus_lifestyle", 28_000,
       (17_000, 27_000, 43_000), (1_100, 1_800, 2_900), 0.70, 0.80),
    _m(18, "Exam Season Vlogs", C, "study_routines", 39_000,
       (24_000, 38_000, 60_000), (1_300, 2_100, 3_400), 0.52, 0.88),
    _m(19, "Campus Food Trail", C, "campus_food", 54_000,
       (41_000, 62_000, 94_000), (2_300, 3_600, 5_600), 0.41, 0.87),
    _m(20, "Home Workout Hindi", F, "home_workout", 88_000,
       (72_000, 104_000, 150_000), (4_100, 6_200, 9_300), 0.58, 0.92),
    _m(21, "Yoga Mornings", F, "yoga_routine", 51_000,
       (38_000, 54_000, 77_000), (2_400, 3_500, 5_100), 0.63, 0.94),
    _m(22, "Protein on a Budget", F, "protein_diet", 76_000,
       (60_000, 88_000, 129_000), (3_200, 4_900, 7_500), 0.38, 0.85),
    _m(23, "Beard and Skin Lab", G, "mens_skincare", 64_000,
       (49_000, 70_000, 100_000), (2_900, 4_300, 6_400), 0.79, 0.89),
    _m(24, "Quick Style Tips", G, "mens_fashion", 83_000,
       (58_000, 84_000, 122_000), (2_700, 4_100, 6_200), 0.49, 0.86),
    _m(25, "Relatable Sketches", Y, "comedy_sketch", 175_000,
       (190_000, 290_000, 442_000), (7_800, 12_400, 19_700), 0.33, 0.87),
    _m(26, "Desi Office Humour", Y, "comedy_sketch", 120_000,
       (110_000, 168_000, 257_000), (4_600, 7_300, 11_600), 0.29, 0.90),
    _m(27, "Late Night Betting Jokes", Y, "comedy_sketch", 98_000,
       (90_000, 141_000, 221_000), (3_700, 6_100, 10_000), 0.24, 0.81, safety=False),
    _m(28, "Budget Phone Reviews", T, "budget_smartphones", 135_000,
       (105_000, 149_000, 211_000), (4_800, 7_100, 10_500), 0.22, 0.93),
    _m(29, "Student Laptop Guide", T, "student_laptops", 67_000,
       (43_000, 63_000, 92_000), (2_100, 3_200, 4_900), 0.36, 0.92),
    _m(30, "Earbuds Under Budget", T, "budget_audio", 56_000,
       (35_000, 51_000, 74_000), (1_800, 2_700, 4_100), 0.25, 0.90),
)  # fmt: skip


def _extra(
    num: int, alias: str, category: str, topic: str, price: int, views: int, reliability: float
) -> MockCreator:
    """A creator outside the worked example: ranges and likes follow from the middle forecast."""
    eng = round(views * 0.055)
    return _m(
        num, alias, category, topic, price,
        (round(views * 0.72), views, round(views * 1.42)),
        (round(eng * 0.68), eng, round(eng * 1.50)),
        0.30, reliability,
    )  # fmt: skip


H, D, A, V, M, P = (
    "home_interior",
    "food_beverage",
    "fashion_apparel",
    "travel_tourism",
    "personal_finance",
    "parenting_family",
)
MOCK_CREATORS += (
    _extra(31, "Small Flat Makeovers", H, "home_makeover", 72_000, 96_000, 0.93),
    _extra(32, "Rented Home Decor", H, "home_decor", 48_000, 69_000, 0.90),
    _extra(33, "Modular Kitchen Guide", H, "modular_kitchen", 110_000, 142_000, 0.92),
    _extra(34, "Middle Class Interiors", H, "home_interior", 150_000, 205_000, 0.88),
    _extra(35, "Weekend DIY Home", H, "home_makeover", 36_000, 47_000, 0.86),
    _extra(36, "Everyday Indian Recipes", D, "home_recipes", 125_000, 188_000, 0.94),
    _extra(37, "Street Food Trails", D, "street_food_tours", 160_000, 236_000, 0.89),
    _extra(38, "Filter Coffee Notes", D, "coffee_and_tea", 44_000, 61_000, 0.91),
    _extra(39, "Tiffin Box Ideas", D, "home_recipes", 58_000, 82_000, 0.90),
    _extra(40, "Chai and Snacks", D, "coffee_and_tea", 67_000, 90_000, 0.87),
    _extra(41, "Saree Styling Studio", A, "ethnic_wear", 92_000, 121_000, 0.91),
    _extra(42, "Sneaker Shelf India", A, "sneakers_streetwear", 78_000, 104_000, 0.88),
    _extra(43, "Thrift and Style", A, "fashion_apparel", 39_000, 54_000, 0.89),
    _extra(44, "Kurti Lookbook", A, "ethnic_wear", 56_000, 75_000, 0.92),
    _extra(45, "Office Wear Edit", A, "fashion_apparel", 130_000, 168_000, 0.87),
    _extra(46, "Hill Station Weekends", V, "hill_station_trips", 105_000, 149_000, 0.90),
    _extra(47, "Budget Train Journeys", V, "travel_tourism", 62_000, 91_000, 0.93),
    _extra(48, "Hotel Room Reviews", V, "hotel_stays", 88_000, 112_000, 0.86),
    _extra(49, "Family Road Trips", V, "travel_tourism", 140_000, 186_000, 0.89),
    _extra(50, "Trek Notes Himalaya", V, "hill_station_trips", 46_000, 63_000, 0.92),
    _extra(51, "SIP Explained Simply", M, "mutual_funds_sip", 118_000, 139_000, 0.94),
    _extra(52, "Credit Card Compared", M, "cards_and_credit", 99_000, 117_000, 0.88),
    _extra(53, "First Salary Money", M, "personal_finance", 52_000, 66_000, 0.91),
    _extra(54, "Insurance Decoded", M, "insurance_cover", 64_000, 71_000, 0.90),
    _extra(55, "Household Budgeting", M, "personal_finance", 41_000, 53_000, 0.89),
    _extra(56, "New Parent Diaries", P, "baby_care", 74_000, 98_000, 0.92),
    _extra(57, "Pregnancy Week by Week", P, "pregnancy_care", 90_000, 115_000, 0.91),
    _extra(58, "Toddler Meal Plans", P, "parenting_family", 49_000, 64_000, 0.88),
    _extra(59, "Two Kids and a Dog", P, "parenting_family", 135_000, 181_000, 0.87),
    _extra(60, "Baby Gear Tested", P, "baby_care", 57_000, 73_000, 0.93),
    _extra(61, "Hostel Stand-up Nights", Y, "comedy_sketch", 63_000, 99_000, 0.88),
    _extra(62, "Family WhatsApp Jokes", Y, "comedy_sketch", 84_000, 128_000, 0.91),
    _extra(63, "Mimicry Express", Y, "comedy_entertainment", 51_000, 77_000, 0.86),
    _extra(64, "Smart Home Hindi", T, "tech_gadgets", 86_000, 118_000, 0.90),
    _extra(65, "Gym Beginner Guide", F, "fitness_wellness", 59_000, 83_000, 0.89),
    _extra(66, "Daily Shave Club", G, "mens_grooming", 47_000, 62_000, 0.90),
    _extra(67, "Beard Oil Reviews", G, "mens_skincare", 71_000, 93_000, 0.92),
)
_BY_ID = {c.creator_id: c for c in MOCK_CREATORS}


class MockIntelAdapter:
    async def predict(
        self, creator_ids: Sequence[str], feature_cutoff_at: datetime | None = None
    ) -> list[dict[str, Any]]:
        cutoff = (feature_cutoff_at or datetime.now(UTC)).isoformat()
        rows = []
        for c in (_BY_ID[i] for i in creator_ids if i in _BY_ID):
            v, e = c.views, c.eng
            rows.append(
                {
                    "creator_id": c.creator_id,
                    "pred_views_low": v[0], "pred_views_med": v[1], "pred_views_high": v[2],
                    "pred_eng_low": e[0], "pred_eng_med": e[1], "pred_eng_high": e[2],
                    "uncertainty_score": min(10.0, round((v[2] - v[0]) / max(v[1], 1), 4)),
                    "model_version": MOCK_MODEL_VERSION,
                    "feature_cutoff_at": cutoff,
                    "top_feature_drivers": ["simulated_fixture"],
                    "sample_posts_used": c.posts,
                }
            )  # fmt: skip
        return rows


class MockAuditorAdapter:
    """Brand fit is fixed for the worked sunscreen brief. Otherwise only the kind of creator the
    brief calls for fits, and more closely when it names the creator's topic."""

    async def assess(
        self, brief_text: str, product_keywords: Sequence[str], creator_ids: Sequence[str]
    ) -> tuple[str, list[dict[str, Any]]]:
        text = f"{brief_text} {' '.join(product_keywords)}".lower()
        skincare = any(w in text for w in ("sunscreen", "spf", "skincare", "skin care"))
        wanted = next((k for k, phrase in CREATOR_KINDS.items() if phrase in text), None)
        rows = []
        for c in (_BY_ID[i] for i in creator_ids if i in _BY_ID):
            named = any(k in text for k in TOPIC_BY_SLUG[c.topic].keywords)
            kind_fit = (0.92 if named else 0.82) if c.category == wanted else 0.35
            fit = c.fit if skincare else kind_fit
            note = (
                "Simulated profile: metrics sit within peer bands."
                if c.severity == "low"
                else "Simulated profile: unusual engagement dispersion; manual review recommended."
            )
            rows.append(
                {
                    "creator_id": c.creator_id,
                    "reliability_score": c.reliability,
                    "anomaly_severity": c.severity,
                    "brand_fit_score": round(fit, 2),
                    "safety_pass": c.safety,
                    "anomaly_indicators": [],
                    "evidence": [note],
                    "warnings": [] if c.severity == "low" else [note],
                    "confidence": 0.5,
                    "limitations": "Simulated fixture; not derived from any real creator.",
                }
            )
        return MOCK_AUDITOR_VERSION, rows
