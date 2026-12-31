"""Optimizer invariants, brute-force parity, relaxation and evidence."""

from __future__ import annotations

import contextlib
import itertools
import random
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services.evaluation.baseline import top_followed
from app.services.optimizer.evidence import (
    build_allocations,
    build_exclusions,
    counterfactual,
    spend_for,
    summarize,
)
from app.services.optimizer.relaxation import elastic_slacks, recovery_patches
from app.services.optimizer.solver import guardrail_codes, solve
from app.services.optimizer.types import DIMINISHING, InfeasibleError, SolverConfig
from tests.factories import candidate, random_pool, worked_pool


def check_invariants(pool, cfg, sol):
    by_id = {c.creator_id: c for c in pool}
    spend = {i: spend_for(by_id[i], n) for i, n in sol.posts.items()}
    total = sum(spend.values())
    assert total == sol.spend_inr <= cfg.budget_inr
    assert cfg.min_creators <= len(spend) <= cfg.max_creators
    assert all(1 <= n <= cfg.max_posts for n in sol.posts.values())
    assert all(s <= cfg.max_share * cfg.budget_inr for s in spend.values())
    for i in sol.posts:
        assert i not in cfg.force_exclude
        assert not guardrail_codes(by_id[i], cfg) or i in cfg.force_include
    assert cfg.force_include <= sol.posts.keys()
    if cfg.rising_floor and not sol.relaxed_defaults:
        rising = sum(s for i, s in spend.items() if by_id[i].is_rising)
        assert rising >= cfg.rising_floor * total - 1


@pytest.mark.parametrize("seed", range(50))
def test_random_pools_hold_every_invariant(seed):
    pool = random_pool(seed, 40)
    rng = random.Random(seed)
    cfg = SolverConfig(
        budget_inr=rng.choice([300_000, 600_000, 1_000_000, 2_500_000]),
        min_creators=rng.choice([1, 3, 4]),
        rising_floor=rng.choice([0.0, 0.3, 0.6]),
        rising_floor_is_default=True,
        max_share=rng.choice([0.35, 0.5]),
    )
    try:
        sol = solve(pool, cfg)
    except InfeasibleError:
        slacks = elastic_slacks(pool, cfg)
        assert slacks is None or max(slacks.values()) > 0
        return
    check_invariants(pool, cfg, sol)


def brute_force(pool, cfg, v_star=None, e_star=None):
    """Exhaustive best value of views, engagement, or the normalized blend."""
    best_v = best_e = best_u = 0.0
    eff = [c.effective(cfg.risk_lambda) for c in pool]
    for combo in itertools.product(range(4), repeat=len(pool)):
        costs = [spend_for(c, n) for c, n in zip(pool, combo, strict=True)]
        total = sum(costs)
        if total > cfg.budget_inr or max(costs) > cfg.max_share * cfg.budget_inr:
            continue
        if not cfg.min_creators <= sum(n > 0 for n in combo) <= cfg.max_creators:
            continue
        if any(n and guardrail_codes(c, cfg) for c, n in zip(pool, combo, strict=True)):
            continue
        rising = sum(s for c, s in zip(pool, costs, strict=True) if c.is_rising)
        if rising < cfg.rising_floor * total - 1e-9:
            continue
        w = [sum(DIMINISHING[:n]) for n in combo]
        v = sum(a * e[0] for a, e in zip(w, eff, strict=True))
        g = sum(a * e[1] for a, e in zip(w, eff, strict=True))
        best_v, best_e = max(best_v, v), max(best_e, g)
        if v_star:
            best_u = max(best_u, cfg.weight_reach * v / v_star + cfg.weight_engagement * g / e_star)
    return best_v, best_e, best_u


@pytest.mark.parametrize("seed", range(12))
def test_matches_brute_force_on_five_creators(seed):
    pool = random_pool(1000 + seed, 5)
    cfg = SolverConfig(
        budget_inr=400_000, min_creators=1, max_share=0.6, rising_floor=0.3 * (seed % 2)
    )
    v, e, _ = brute_force(pool, cfg)
    if v == 0:
        with contextlib.suppress(InfeasibleError):
            assert not solve(pool, cfg).posts
        return
    sol = solve(pool, cfg)
    _, _, u = brute_force(pool, cfg, v, e)
    assert sol.utopia_views == pytest.approx(v, rel=1e-6)
    assert sol.utopia_eng == pytest.approx(e, rel=1e-6)
    assert sol.objective == pytest.approx(u, abs=1e-6)


def test_result_does_not_depend_on_input_order():
    pool, cfg = random_pool(7, 40), SolverConfig(budget_inr=1_000_000, rising_floor=0.2)
    first = solve(pool, cfg)
    random.Random(1).shuffle(pool)
    assert solve(pool, cfg).posts == first.posts == solve(pool, cfg).posts


def test_worked_example_and_baseline_match_the_spec():
    pool = worked_pool()
    by_id = {c.creator_id: c for c in pool}
    s = summarize(by_id, solve(pool, SolverConfig(budget_inr=1_000_000)).posts, 1_000_000)
    assert (s.creators_selected, s.total_posts) == (7, 13)
    assert (s.expected_views.low, s.expected_views.median) == (1_274_040, 1_689_560)
    assert (s.expected_engagement.median, s.expected_engagement.high) == (116_532, 157_920)
    assert s.total_spend_inr == 997_700  # Spec says 997,850; list prices round to Rs 500.
    base = top_followed([(c.creator_id, c.followers, c.slot_costs) for c in pool], 1_000_000)
    b = summarize(by_id, base, 1_000_000)
    assert (b.total_spend_inr, b.expected_views.median, b.estimated_cpe_inr) == (
        992_000, 1_360_000, 16.64,
    )  # fmt: skip


def test_plan_changes_when_predictions_change():
    pool, cfg = worked_pool(), SolverConfig(budget_inr=1_000_000)
    before = solve(pool, cfg).posts
    assert "cr_in_007" not in before
    boosted = [
        c if c.creator_id != "cr_in_007" else candidate("cr_in_007", 220_000, 2e6, 90_000)
        for c in pool
    ]
    assert "cr_in_007" in solve(boosted, cfg).posts


def test_guardrails_beat_reach_and_disagreement_is_reported():
    pool, cfg = worked_pool(), SolverConfig(budget_inr=1_000_000)
    by_id = {c.creator_id: c for c in pool}
    sol = solve(pool, cfg)
    flagged = build_exclusions(by_id, sol, cfg)[0]
    assert flagged.creator_id == "cr_in_006"
    assert flagged.agent_disagreement
    assert flagged.reason_codes == ["HIGH_ANOMALY_FLAG", "RELIABILITY_BELOW_MIN"]
    assert "fraud" not in flagged.detail.lower()


def test_disagreement_needs_a_relevant_creator_another_agent_wanted():
    good = [candidate(f"g{i}", 50_000, 100_000, 3_000, growth=0) for i in range(5)]
    held = [
        candidate("forecast", 50_000, 400_000, 9_000, rel=0.4, growth=0),  # Great value, unsteady.
        candidate("topic", 50_000, 10_000, 100, rel=0.4, growth=6),  # Rising topic, poor value.
        candidate("nobody", 50_000, 10_000, 100, rel=0.4, growth=0),
        candidate("off_topic", 50_000, 400_000, 9_000, rel=0.4, fit=0.2, growth=6),
    ]
    cfg = SolverConfig(budget_inr=250_000, rising_floor=0)
    pool = [*good, *held]
    found = build_exclusions({c.creator_id: c for c in pool}, solve(pool, cfg), cfg)
    wanted = {e.creator_id: e.supported_by for e in found if e.agent_disagreement}
    assert wanted == {"forecast": ["influencer_intel"], "topic": ["trend_scout"]}


def test_override_applies_only_to_the_named_creator_and_never_to_safety():
    pool = [*worked_pool(), candidate("unsafe", 50_000, 9e6, 5e5, safety=False)]
    cfg = SolverConfig(
        budget_inr=1_000_000,
        force_include=frozenset({"cr_in_006", "unsafe"}),
        override_guardrails=True,
    )
    posts = solve(pool, cfg).posts
    assert "cr_in_006" in posts
    assert not {"unsafe", "cr_in_012", "cr_in_010"} & posts.keys()


def test_counterfactuals_force_in_and_out():
    pool, cfg = worked_pool(), SolverConfig(budget_inr=1_000_000)
    by_id = {c.creator_id: c for c in pool}
    posts = solve(pool, cfg).posts
    forced = counterfactual(by_id, posts, cfg, "cr_in_007")
    assert forced.feasible
    assert forced.required_spend_inr == 220_000
    assert not forced.requires_guardrail_override
    assert counterfactual(by_id, posts, cfg, "cr_in_006").requires_guardrail_override
    removed = counterfactual(by_id, posts, cfg, "cr_in_005")
    assert removed.feasible
    assert removed.median_engagement_delta < 0


def test_infeasible_plan_gets_minimal_slack_and_working_patches():
    pool = [candidate(f"c{i}", 200_000, 1e5, 5e3) for i in range(6)]
    cfg = SolverConfig(budget_inr=600_000, min_creators=4)
    with pytest.raises(InfeasibleError):
        solve(pool, cfg)
    slacks = elastic_slacks(pool, cfg)
    assert slacks["budget_inr"] == pytest.approx(200_000)
    assert slacks["min_creators"] == 0
    patches = recovery_patches(pool, cfg)
    assert patches
    assert {"min_creators": 3} in [p.patch for p in patches]


def test_only_default_rising_floor_is_relaxed_and_it_is_disclosed():
    pool = [candidate(f"c{i}", 50_000, 1e5, 5e3, growth=0) for i in range(6)]
    cfg = SolverConfig(budget_inr=600_000, rising_floor_is_default=True)
    assert solve(pool, cfg).relaxed_defaults == ("min_rising_topic_budget_share",)
    with pytest.raises(InfeasibleError):
        solve(pool, cfg.updated(rising_floor_is_default=False))


def test_every_unpurchased_slot_has_a_true_reason():
    pool, cfg = worked_pool(), SolverConfig(budget_inr=1_000_000)
    by_id = {c.creator_id: c for c in pool}
    sol = solve(pool, cfg)
    for a in build_allocations(by_id, sol, cfg):
        c, n = by_id[a.creator_id], a.posts_allocated
        if n < 3:
            nxt = a.slot_evidence[n]
            if "cap" in nxt.reason:
                assert spend_for(c, n + 1) > 350_000
            elif "budget" in nxt.reason:
                assert sol.spend_inr + nxt.cost_inr > 1_000_000


def test_solves_survive_short_lived_threads():
    """The solver library once froze when threads that had used it were replaced."""
    pool, cfg = random_pool(3, 40), SolverConfig(budget_inr=1_000_000)
    expected = solve(pool, cfg).posts
    for _ in range(6):
        with ThreadPoolExecutor(4) as threads:
            assert all(s.posts == expected for s in threads.map(lambda _: solve(pool, cfg), "1234"))
