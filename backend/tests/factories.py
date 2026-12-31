"""Deterministic candidate builders shared by optimizer tests."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np

from app.adapters.mocks import MOCK_CREATORS
from app.schemas.auditor import CreatorAudit
from app.schemas.intel import CreatorPrediction
from app.schemas.trend import TopicTrend
from app.services.optimizer.types import Candidate
from app.services.pricing.rate_card import slot_costs

# Growth and confidence stated in the worked example (docs/API_CONTRACTS.md, frontend fixtures).
WORKED_TRENDS = {
    "invisible_gel_sunscreen": (24.0, 0.87), "skincare_routine_india": (22.0, 0.87),
    "college_skincare": (19.0, 0.85), "mens_grooming_spf": (16.0, 0.83),
    "spf_pa_testing": (26.0, 0.88), "campus_lifestyle": (11.0, 0.80),
    "airport_fashion": (4.0, 0.80), "sweatproof_sunscreen": (17.5, 0.85),
    "gpu_benchmarks": (2.0, 0.80), "student_skincare_budget": (6.5, 0.70),
}  # fmt: skip


def trend(slug: str, growth: float, conf: float = 0.8) -> TopicTrend:
    return TopicTrend(
        topic_slug=slug,
        direction="rising" if growth >= 5 else "declining" if growth <= -5 else "stable",
        forecast_growth_pct=growth, pi80_low=None, pi80_high=None, confidence=conf,
        multiplier=round(min(1.35, max(0.75, 1 + conf * growth / 100)), 4),
        method="fixture", weeks_used=52, last_observed_week=None, sources=[], is_simulated=True,
    )  # fmt: skip


def candidate(
    cid: str, price: int, views: float, eng: float, *, fit: float = 0.9, rel: float = 0.9,
    severity: str = "low", safety: bool = True, growth: float = 20.0,
) -> Candidate:  # fmt: skip
    return Candidate(
        creator_id=cid, display_alias=cid, tier="micro", followers=price, is_simulated=True,
        slot_costs=slot_costs(price),
        prediction=CreatorPrediction(
            creator_id=cid, pred_views_low=views * 0.7, pred_views_med=views,
            pred_views_high=views * 1.4, pred_eng_low=eng * 0.7, pred_eng_med=eng,
            pred_eng_high=eng * 1.4, uncertainty_score=0.7, model_version="t",
            feature_cutoff_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        audit=CreatorAudit(
            creator_id=cid, reliability_score=rel, anomaly_severity=severity,
            brand_fit_score=fit, safety_pass=safety,
        ),
        trend=trend("t", growth),
    )  # fmt: skip


def worked_pool() -> list[Candidate]:
    pool = []
    for m in MOCK_CREATORS[:12]:
        c = candidate(
            m.creator_id, m.price, m.views[1], m.eng[1], fit=m.fit, rel=m.reliability,
            severity=m.severity, safety=m.safety,
        )  # fmt: skip
        g, conf = WORKED_TRENDS[m.topic]
        pred = c.prediction.model_copy(
            update={
                "pred_views_low": m.views[0], "pred_views_high": m.views[2],
                "pred_eng_low": m.eng[0], "pred_eng_high": m.eng[2],
            }
        )  # fmt: skip
        pool.append(
            c.model_copy(
                update={"prediction": pred, "trend": trend(m.topic, g, conf),
                        "followers": m.followers, "display_alias": m.alias}
            )
        )  # fmt: skip
    return pool


def random_pool(seed: int, n: int) -> list[Candidate]:
    rng = np.random.default_rng(seed)
    pool = []
    for i in range(n):
        price = int(rng.integers(8, 500)) * 500
        views = price * rng.uniform(0.5, 4)
        pool.append(
            candidate(
                f"c{i:03d}", price, views, views * rng.uniform(0.01, 0.1),
                fit=round(rng.uniform(0.5, 1), 3), rel=round(rng.uniform(0.6, 1), 3),
                severity=str(rng.choice(["low", "medium", "high"], p=[0.8, 0.12, 0.08])),
                safety=bool(rng.random() > 0.05), growth=round(rng.uniform(-20, 40), 2),
            )
        )  # fmt: skip
    return pool
