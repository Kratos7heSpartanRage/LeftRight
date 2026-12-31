"""HiGHS MILP: slot binaries, eight named constraint families, two-phase utopia scaling."""

from __future__ import annotations

import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix

from app.services.optimizer.types import (
    DIMINISHING,
    Candidate,
    InfeasibleError,
    Solution,
    SolverConfig,
)

COST_UNIT = 50  # All slot costs are multiples of 50, so budget rows are integral.
K = 3
TIME_LIMIT_S = 4.0
FloatArray = NDArray[np.float64]

# HiGHS can freeze for good when threads that used it end and new ones start. Every solve runs
# on these threads, which live as long as the process, whatever thread asked for it.
SOLVER_THREADS = 4
_SOLVERS = ThreadPoolExecutor(SOLVER_THREADS, thread_name_prefix="solver")


def run_milp(**problem: Any) -> Any:
    return _SOLVERS.submit(milp, **problem).result()


def guardrail_codes(c: Candidate, cfg: SolverConfig) -> list[str]:
    """Auditor gates that make a creator ineligible (constraints 5 and 6)."""
    codes = []
    if not c.audit.safety_pass:
        codes.append("SAFETY_GATE_FAILED")
    if cfg.avoid_high_anomaly and c.audit.anomaly_severity == "high":
        codes.append("HIGH_ANOMALY_FLAG")
    if c.audit.reliability_score < cfg.min_reliability:
        codes.append("RELIABILITY_BELOW_MIN")
    if c.audit.brand_fit_score < cfg.min_brand_fit:
        codes.append("BRAND_FIT_BELOW_MIN")
    return codes


def is_eligible(c: Candidate, cfg: SolverConfig) -> bool:
    if c.creator_id in cfg.force_exclude:
        return False
    codes = guardrail_codes(c, cfg)
    if not codes:
        return True
    # A human may override statistical guardrails per creator, but never the safety gate.
    return (
        cfg.override_guardrails
        and c.creator_id in cfg.force_include
        and "SAFETY_GATE_FAILED" not in codes
    )


@dataclass
class ConstraintBuilder:
    """Collects named sparse rows ``lb <= a.z <= ub``."""

    n_vars: int
    names: list[str] = field(default_factory=list)
    _rows: list[int] = field(default_factory=list)
    _cols: list[int] = field(default_factory=list)
    _vals: list[float] = field(default_factory=list)
    lb: list[float] = field(default_factory=list)
    ub: list[float] = field(default_factory=list)

    def add(
        self, name: str, cols: Sequence[int], vals: Sequence[float], lb: float, ub: float
    ) -> None:
        self._rows.extend([len(self.names)] * len(cols))
        self._cols.extend(cols)
        self._vals.extend(vals)
        self.names.append(name)
        self.lb.append(lb)
        self.ub.append(ub)

    def build(self) -> LinearConstraint:
        a = csr_matrix((self._vals, (self._rows, self._cols)), shape=(len(self.names), self.n_vars))
        return LinearConstraint(a, self.lb, self.ub)


@dataclass
class Model:
    """Shared feasible region for the utopia, final and elastic solves."""

    candidates: list[Candidate]
    cfg: SolverConfig
    costs: FloatArray
    views: FloatArray
    eng: FloatArray
    var_lb: FloatArray
    var_ub: FloatArray

    @property
    def n(self) -> int:
        return len(self.candidates)

    def add_constraints(self, b: ConstraintBuilder, slack: dict[str, Any] | None = None) -> None:
        """Add families 1-4 and 7; ``slack`` maps a family to its elastic column(s)."""
        n, cfg, s = self.n, self.cfg, slack or {}
        all_cols = list(range(n * K))
        units = (self.costs / COST_UNIT).tolist()
        budget_units = cfg.budget_inr // COST_UNIT
        inf = float("inf")

        def elastic(name: str) -> tuple[list[int], list[float]]:
            return ([s[name]], [-1.0]) if name in s else ([], [])

        cols, vals = elastic("budget")
        b.add("budget", all_cols + cols, units + vals, -inf, budget_units)
        for i in range(n):
            for k in range(1, K):
                j = i * K + k
                b.add("slot_precedence", [j, j - 1], [1.0, -1.0], -inf, 0.0)
        firsts = list(range(0, n * K, K))
        b.add("max_creators", firsts, [1.0] * n, -inf, cfg.max_creators)
        extra = [s["min_creators"]] if "min_creators" in s else []
        b.add("min_creators", firsts + extra, [1.0] * (n + len(extra)), cfg.min_creators, inf)
        cap_units = int(cfg.max_share * cfg.budget_inr + 1e-6) // COST_UNIT
        for i in range(n):
            own = list(range(i * K, i * K + K))
            cap_extra = [s["cap"] + i] if "cap" in s else []
            b.add(
                "concentration_cap",
                own + cap_extra,
                units[i * K : i * K + K] + [-1.0] * len(cap_extra),
                -inf,
                cap_units,
            )
        if cfg.rising_floor > 0:
            coef = [
                u * ((1.0 if self.candidates[j // K].is_rising else 0.0) - cfg.rising_floor)
                for j, u in enumerate(units)
            ]
            extra = [s["rising"]] if "rising" in s else []
            b.add("rising_floor", all_cols + extra, coef + [1.0] * len(extra), 0.0, inf)


def build_model(candidates: Sequence[Candidate], cfg: SolverConfig) -> Model:
    # Sorting makes the result independent of the caller's ordering.
    pool = sorted(candidates, key=lambda c: c.creator_id)
    n = len(pool)
    costs, views, eng = np.zeros(n * K), np.zeros(n * K), np.zeros(n * K)
    lb, ub = np.zeros(n * K), np.zeros(n * K)
    for i, c in enumerate(pool):
        v, e = c.effective(cfg.risk_lambda)
        eligible = is_eligible(c, cfg)
        for k in range(K):
            j = i * K + k
            costs[j] = c.slot_costs[k]
            views[j], eng[j] = DIMINISHING[k] * v, DIMINISHING[k] * e
            ub[j] = 1.0 if eligible and k < cfg.max_posts else 0.0
        if eligible and c.creator_id in cfg.force_include:
            lb[i * K] = 1.0
    return Model(pool, cfg, costs, views, eng, lb, ub)


def _maximize(m: Model, constraint: LinearConstraint, value: FloatArray) -> tuple[Any, float]:
    scale = max(float(np.max(np.abs(value), initial=0.0)), 1e-12)
    res = run_milp(
        c=-value / scale,
        integrality=np.ones(value.size),
        bounds=Bounds(m.var_lb, m.var_ub),
        constraints=constraint,
        options={"mip_rel_gap": 1e-9, "time_limit": TIME_LIMIT_S},
    )
    if res.x is None:
        raise InfeasibleError(res.message)
    return np.round(res.x), float(res.mip_gap or 0.0)


def _solve_once(candidates: Sequence[Candidate], cfg: SolverConfig) -> Solution:
    start = time.perf_counter()
    # Creators who fail a check can never be picked, so leaving them out changes nothing
    # about the answer and makes the model many times smaller.
    pool = [c for c in candidates if is_eligible(c, cfg)]
    if not pool:
        raise InfeasibleError("no eligible creators")
    m = build_model(pool, cfg)
    builder = ConstraintBuilder(m.n * K)
    m.add_constraints(builder)
    constraint = builder.build()

    zv, _ = _maximize(m, constraint, m.views)
    ze, _ = _maximize(m, constraint, m.eng)
    v_star, e_star = max(float(m.views @ zv), 1e-9), max(float(m.eng @ ze), 1e-9)
    utility = cfg.weight_reach * m.views / v_star + cfg.weight_engagement * m.eng / e_star
    z, gap = _maximize(m, constraint, utility)

    posts = {
        c.creator_id: int(z[i * K : i * K + K].sum())
        for i, c in enumerate(m.candidates)
        if z[i * K] > 0.5
    }
    solution = Solution(
        posts=posts,
        spend_inr=round(float(m.costs @ z)),
        utopia_views=v_star,
        utopia_eng=e_star,
        achieved_views=float(m.views @ z),
        achieved_eng=float(m.eng @ z),
        objective=float(utility @ z),
        mip_gap=gap,
        solve_time_ms=(time.perf_counter() - start) * 1000,
    )
    if solution.spend_inr > cfg.budget_inr:  # Defence in depth; the DB also enforces this.
        raise RuntimeError("solver returned an over-budget plan")
    return solution


def solve(candidates: Sequence[Candidate], cfg: SolverConfig) -> Solution:
    """Solve; if infeasible only because of a system default, relax and disclose it."""
    try:
        return _solve_once(candidates, cfg)
    except InfeasibleError:
        if cfg.rising_floor > 0 and cfg.rising_floor_is_default:
            return _solve_once(candidates, cfg.updated(rising_floor=0.0)).with_relaxed(
                "min_rising_topic_budget_share"
            )
        raise
