"""Rate cards and Check 4 mechanics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.services.evaluation.backtest import Cell, paired_lift, run_cell
from app.services.evaluation.baseline import top_followed
from app.services.pricing.rate_card import first_post_price, slot_costs
from tests.factories import candidate, trend

A, B, C = "india_2026_midmarket", "india_2026_agency_premium", "india_2026_view_linear"


@pytest.mark.parametrize("followers", [500, 9_000, 50_000, 400_000, 3_000_000])
def test_bundles_are_monotonic_and_rounded(followers):
    for regime in (A, B):
        price = first_post_price(regime, followers, None)
        costs = slot_costs(price)
        assert price % 500 == 0
        assert costs[0] >= costs[1] >= costs[2] > 0
        assert all(c % 50 == 0 for c in costs)


def test_regimes():
    assert first_post_price(A, 50_000, None) == first_post_price(B, 50_000, None)
    assert first_post_price(B, 2_000_000, None) > first_post_price(A, 2_000_000, None)
    assert first_post_price(C, None, 100_000) == 60_000
    assert first_post_price(A, None, 100_000) is None


def test_top_followed_skips_unaffordable_and_respects_budget():
    pool = [
        ("a", 9.0, slot_costs(80_000)),
        ("b", 8.0, slot_costs(50_000)),
        ("c", 7.0, slot_costs(20_000)),
    ]
    assert top_followed(pool, 100_000) == {"a": 1, "c": 1}
    assert top_followed(pool, 160_000, 3) == {"a": 2}


def test_cell_scores_the_first_chronological_uploads():
    pool = [candidate(f"c{i}", 50_000, 1e5 + i, 5e3, growth=0) for i in range(6)]
    frame = pd.DataFrame(
        {
            "followers": [50_000.0] * 6, "median_views": [1e5] * 6, "median_eng": [5e3] * 6,
            "tier": ["micro"] * 6, "prediction": [c.prediction for c in pool],
            "audit": [c.audit for c in pool],
        },
        index=[c.creator_id for c in pool],
    )  # fmt: skip
    outcomes = {c.creator_id: [(10, 1), (100, 10), (1000, 100), (9999, 999)] for c in pool}
    cell = Cell(pd.Timestamp("2019-01-01", tz="UTC"), "x", frame, outcomes, trend("x", 0))
    r = run_cell(cell, 600_000, "A")
    base = r["top_followed_1_post"]
    assert (base["posts"], base["views"]) == (6, 60)
    ours = r["milp_lgbm_cqr"]
    assert ours["spend_inr"] <= 600_000
    assert ours["views"] < 9999


def test_paired_lift():
    cells = [
        {"a": {"views": 2 * v}, "b": {"views": v}}
        for v in np.random.default_rng(1).integers(1e4, 1e6, 20)
    ]
    out = paired_lift(cells, "a", "b", "views", 200, 42)
    assert out["pooled_lift_pct"] == out["pooled_ci95_low"] == out["pooled_ci95_high"] == 100
    assert out["win_rate"] == 1
