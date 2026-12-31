"""Simulated 30-creator pool (6 verticals). Fictional data, always labelled as simulated.

``cr_in_001``-``cr_in_012`` follow the worked example in docs/MATHEMATICAL_SPECS.md.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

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
    """Brand fit is fixed for the worked sunscreen brief and category-based otherwise."""

    async def assess(
        self, brief_text: str, product_keywords: Sequence[str], creator_ids: Sequence[str]
    ) -> tuple[str, list[dict[str, Any]]]:
        text = f"{brief_text} {' '.join(product_keywords)}".lower()
        skincare = any(w in text for w in ("sunscreen", "spf", "skincare", "skin care"))
        rows = []
        for c in (_BY_ID[i] for i in creator_ids if i in _BY_ID):
            words = {*c.category.split("_"), *c.topic.split("_")}
            hits = sum(1 for w in words if len(w) > 3 and w in text)
            fit = c.fit if skincare else min(0.95, 0.45 + 0.27 * hits)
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
