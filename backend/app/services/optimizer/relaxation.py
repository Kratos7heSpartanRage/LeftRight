"""Phase-1 elastic relaxation: diagnose infeasibility and propose verified patches."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from typing import Any

import numpy as np
from scipy.optimize import Bounds

from app.schemas.campaign import MAX_BUDGET_INR
from app.schemas.plan import RecoveryPatch
from app.services.optimizer.solver import (
    COST_UNIT,
    TIME_LIMIT_S,
    ConstraintBuilder,
    K,
    build_model,
    guardrail_codes,
    is_eligible,
    run_milp,
    solve,
)
from app.services.optimizer.types import Candidate, InfeasibleError, SolverConfig


def elastic_slacks(candidates: Sequence[Candidate], cfg: SolverConfig) -> dict[str, float] | None:
    """Minimal weighted violation per family (rupees, or creators for ``min_creators``)."""
    m = build_model(candidates, cfg)
    n = m.n
    base = n * K
    slack = {"budget": base, "min_creators": base + 1, "rising": base + 2, "cap": base + 3}
    total = base + 3 + n
    b = ConstraintBuilder(total)
    m.add_constraints(b, slack)

    budget_units = cfg.budget_inr / COST_UNIT
    cost = np.zeros(total)
    cost[slack["min_creators"]] = 1e4
    cost[slack["budget"]] = 10 / budget_units
    cost[slack["rising"]] = 2 / budget_units
    cost[slack["cap"] :] = 5 / budget_units
    integrality = np.zeros(total)
    integrality[:base] = 1
    res = run_milp(
        c=cost,
        integrality=integrality,
        bounds=Bounds(
            np.concatenate([m.var_lb, np.zeros(3 + n)]),
            np.concatenate([m.var_ub, np.full(3 + n, np.inf)]),
        ),
        constraints=b.build(),
        options={"time_limit": TIME_LIMIT_S},
    )
    if res.x is None:
        return None
    x = res.x
    return {
        "budget_inr": round(float(x[slack["budget"]]) * COST_UNIT, 2),
        "min_creators": float(round(x[slack["min_creators"]])),
        "single_creator_cap_inr": round(float(x[slack["cap"] :].max(initial=0)) * COST_UNIT, 2),
        "rising_topic_spend_inr": round(float(x[slack["rising"]]) * COST_UNIT, 2),
    }


def _feasible(candidates: Sequence[Candidate], cfg: SolverConfig) -> bool:
    try:
        solve(candidates, cfg)
    except InfeasibleError:
        return False
    return True


def recovery_patches(candidates: Sequence[Candidate], cfg: SolverConfig) -> list[RecoveryPatch]:
    """Return up to three single-change patches, each re-solved to prove it works."""
    options: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    for n_min in range(cfg.min_creators - 1, 0, -1):
        options.append((f"Accept at least {n_min} creator(s)", {"min_creators": n_min}, {}))
    if cfg.rising_floor > 0:
        options.append(
            (
                "Remove the rising-topic spend floor",
                {"min_rising_topic_budget_share": 0.0},
                {"rising_floor": 0.0},
            )
        )
    for factor in (1.1, 1.25, 1.5, 2.0, 3.0):
        budget = math.ceil(cfg.budget_inr * factor / 50_000) * 50_000
        if cfg.budget_inr < budget <= MAX_BUDGET_INR:
            options.append((f"Raise the budget to ₹{budget:,}", {"budget_inr": budget}, {}))
    for share in (0.5, 0.75, 1.0):
        if share > cfg.max_share:
            options.append(
                (
                    f"Allow up to {share:.0%} of budget on one creator",
                    {"max_single_creator_budget_share": share},
                    {"max_share": share},
                )
            )
    for fit in (0.6, 0.5, 0.4):
        if fit < cfg.min_brand_fit:
            options.append((f"Lower minimum brand fit to {fit:.2f}", {"min_brand_fit": fit}, {}))
    for rel in (0.65, 0.55):
        if rel < cfg.min_reliability:
            options.append(
                (f"Lower minimum reliability to {rel:.2f}", {"min_reliability": rel}, {})
            )

    found: list[RecoveryPatch] = []
    seen: set[str] = set()
    for label, patch, changes in options:
        family = next(iter(patch))
        if family in seen:
            continue
        if _feasible(candidates, cfg.updated(**(changes or patch))):
            seen.add(family)
            found.append(RecoveryPatch(label=label, patch=patch))
        if len(found) == 3:
            break
    return found


def pruned_counts(candidates: Sequence[Candidate], cfg: SolverConfig) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for c in candidates:
        if is_eligible(c, cfg):
            continue
        if c.creator_id in cfg.force_exclude:
            counts["MANAGER_EXCLUDED"] += 1
        counts.update(guardrail_codes(c, cfg))
    return dict(counts)
