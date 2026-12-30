"""Secondary Validation Check 4 sanity check on the Indian YouTube corpus.

Compares a HiGHS MILP allocation (driven by lgbm_cqr_v1.0 predictions) against
a naive Top-Followed baseline at Rs 10,00,000 and Rs 6,00,000 budgets on
subsequent organic posts strictly after the temporal cutoff (2026-10-12).
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from ml.influencer_intel.predictor import InfluencerIntelPredictor

DIMINISHING_WEIGHTS = (1.0, 0.82, 0.65)
BUNDLE_MULTIPLIERS = {1: 1.0, 2: 1.90, 3: 2.70}


def simulated_price_inr(latest_followers: float | None, tier: str) -> float:
    """Simulated 2026 Indian creator base post price (Regime A sub-linear band)."""
    if latest_followers and latest_followers > 0:
        return round(max(12_000.0, 35.0 * (latest_followers ** 0.58)), -2)
    tier_defaults = {
        "nano": 15_000.0,
        "micro": 40_000.0,
        "mid_tier": 95_000.0,
        "macro": 210_000.0,
        "mega": 380_000.0,
    }
    return tier_defaults.get(tier, 45_000.0)


def solve_milp_allocation(
    candidates: pd.DataFrame,
    budget_inr: float,
    max_posts: int = 3,
    max_share: float = 0.35,
) -> dict[str, int]:
    """Solve binary slot MILP maximizing balanced risk-adjusted views + engagement."""
    n = len(candidates)
    # Variables: z_{i,k} for k in {1, 2, 3} posts per creator
    n_vars = n * max_posts
    v_med = candidates["pred_views_med"].to_numpy()
    e_med = candidates["pred_eng_med"].to_numpy()
    v_scale = max(float(v_med.max()), 1.0)
    e_scale = max(float(e_med.max()), 1.0)

    obj = np.zeros(n_vars)
    costs = np.zeros(n_vars)
    for i in range(n):
        p_base = float(candidates.iloc[i]["base_price_inr"])
        u_base = 0.5 * (v_med[i] / v_scale) + 0.5 * (e_med[i] / e_scale)
        for k in range(1, max_posts + 1):
            idx = i * max_posts + (k - 1)
            cum_w = sum(DIMINISHING_WEIGHTS[:k])
            obj[idx] = -(u_base * cum_w)  # minimize negative utility
            costs[idx] = p_base * BUNDLE_MULTIPLIERS[k]

    # Constraints:
    # 1. At most 1 bundle k selected per creator
    # 2. Total spend <= budget_inr
    # 3. Single creator spend <= max_share * budget_inr (if price allows)
    rows = []
    ub = []
    lb = []

    # Budget constraint
    rows.append(costs)
    lb.append(0.0)
    ub.append(budget_inr)

    # At most 1 bundle per creator & single-creator cap
    for i in range(n):
        row_one = np.zeros(n_vars)
        row_cap = np.zeros(n_vars)
        for k in range(1, max_posts + 1):
            idx = i * max_posts + (k - 1)
            row_one[idx] = 1.0
            row_cap[idx] = costs[idx]
        rows.append(row_one)
        lb.append(0.0)
        ub.append(1.0)

        rows.append(row_cap)
        lb.append(0.0)
        ub.append(max_share * budget_inr)

    A = np.vstack(rows)
    res = milp(
        c=obj,
        integrality=np.ones(n_vars),
        bounds=Bounds(0.0, 1.0),
        constraints=LinearConstraint(A, lb, ub),
    )
    alloc: dict[str, int] = {}
    if not res.success:
        return alloc
    x = np.round(res.x).astype(int)
    for i in range(n):
        for k in range(1, max_posts + 1):
            if x[i * max_posts + (k - 1)] == 1:
                alloc[str(candidates.iloc[i]["creator_id"])] = k
    return alloc


def solve_top_followed_baseline(
    candidates: pd.DataFrame,
    budget_inr: float,
) -> dict[str, int]:
    """Greedy Top-Followed baseline (1 post per creator descending by followers)."""
    ordered = candidates.sort_values("latest_followers", ascending=False)
    alloc: dict[str, int] = {}
    remaining = budget_inr
    for row in ordered.itertuples(index=False):
        price = float(row.base_price_inr)
        if price <= remaining:
            alloc[str(row.creator_id)] = 1
            remaining -= price
    return alloc


def evaluate_realized(
    alloc: dict[str, int],
    candidates: pd.DataFrame,
    future_posts: pd.DataFrame,
) -> dict[str, Any]:
    """Measure realized views/engagement on first x_i* chronological posts in test window."""
    price_map = candidates.set_index("creator_id")["base_price_inr"].to_dict()
    total_spend = 0.0
    total_views = 0.0
    total_eng = 0.0
    total_posts = 0

    for cid, k in alloc.items():
        total_spend += float(price_map[cid]) * BUNDLE_MULTIPLIERS[k]
        c_posts = future_posts[future_posts["creator_id"] == cid].sort_values("published_at").head(k)
        total_views += float(c_posts["views_count_clean"].sum())
        total_eng += float(c_posts["eng_count_clean"].sum())
        total_posts += int(len(c_posts))

    return {
        "creators_selected": len(alloc),
        "posts_realized": total_posts,
        "spend_inr": round(total_spend, 2),
        "realized_views": int(total_views),
        "realized_engagement": int(total_eng),
        "realized_cpm_inr": round(total_spend / max(total_views / 1000.0, 1e-6), 2),
        "realized_cpe_inr": round(total_spend / max(total_eng, 1.0), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Secondary Check 4 sanity check on Indian YouTube.")
    parser.add_argument("--data-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--artifact", type=Path, default=Path("ml/influencer_intel/artifacts/youtube_in_lgbm_cqr_v1.0.joblib"))
    parser.add_argument("--cutoff", type=str, default="2026-10-12T12:38:06+00:00")
    parser.add_argument("--out", type=Path, default=Path("evaluation/check4_india_sanity.json"))
    args = parser.parse_args()

    feat_df = pd.read_parquet(args.data_dir / "youtube_in_features.parquet")
    cr_df = pd.read_parquet(args.data_dir / "youtube_in_creators.parquet")
    feat_df["published_at"] = pd.to_datetime(feat_df["published_at"], utc=True)

    cutoff = pd.Timestamp(args.cutoff)
    pre_df = feat_df[feat_df["published_at"] < cutoff]
    post_df = feat_df[feat_df["published_at"] >= cutoff]

    # Active-creator filter applied symmetrically: >=5 prior posts, >=3 realized posts
    pre_counts = pre_df.groupby("creator_id").size()
    post_counts = post_df.groupby("creator_id").size()
    eligible_ids = set(pre_counts[pre_counts >= 5].index) & set(post_counts[post_counts >= 3].index)

    latest_pre = (
        pre_df[pre_df["creator_id"].isin(eligible_ids)]
        .sort_values(["creator_id", "published_at"])
        .groupby("creator_id", as_index=False)
        .tail(1)
        .reset_index(drop=True)
    )

    predictor = InfluencerIntelPredictor.from_artifact(args.artifact)
    preds_df = pd.DataFrame(predictor.predict_batch(latest_pre, feature_cutoff_at=cutoff.to_pydatetime()))
    candidates = preds_df.merge(
        cr_df[["creator_id", "tier", "latest_followers"]], on="creator_id", how="left"
    )
    candidates["latest_followers"] = candidates["latest_followers"].fillna(10_000.0)
    candidates["base_price_inr"] = [
        simulated_price_inr(f, t) for f, t in zip(candidates["latest_followers"], candidates["tier"])
    ]

    budgets = [1_000_000.0, 600_000.0]
    summary: dict[str, Any] = {
        "check": "secondary_check_4_india_youtube_sanity",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "cutoff_utc": cutoff.isoformat(),
        "eligible_creators": int(len(candidates)),
        "pricing_is_simulated": True,
        "non_causal_disclaimer": (
            "Observational historical backtest on subsequent organic posts; "
            "measures allocation efficiency, not causal advertising ROI or sales lift."
        ),
        "budgets": {},
    }

    for b in budgets:
        milp_alloc = solve_milp_allocation(candidates, budget_inr=b)
        base_alloc = solve_top_followed_baseline(candidates, budget_inr=b)
        milp_res = evaluate_realized(milp_alloc, candidates, post_df)
        base_res = evaluate_realized(base_alloc, candidates, post_df)
        views_lift = (milp_res["realized_views"] - base_res["realized_views"]) / max(base_res["realized_views"], 1) * 100.0
        eng_lift = (milp_res["realized_engagement"] - base_res["realized_engagement"]) / max(base_res["realized_engagement"], 1) * 100.0
        summary["budgets"][f"inr_{int(b)}"] = {
            "milp_lgbm_cqr": milp_res,
            "baseline_top_followed": base_res,
            "views_lift_pct": round(views_lift, 2),
            "engagement_lift_pct": round(eng_lift, 2),
        }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved secondary Check 4 sanity check -> {args.out}")
    for bk, bv in summary["budgets"].items():
        print(
            f"[{bk}] MILP views={bv['milp_lgbm_cqr']['realized_views']:,} vs "
            f"TopFollowed={bv['baseline_top_followed']['realized_views']:,} "
            f"(lift={bv['views_lift_pct']:+.1f}% views, {bv['engagement_lift_pct']:+.1f}% eng)"
        )


if __name__ == "__main__":
    main()
