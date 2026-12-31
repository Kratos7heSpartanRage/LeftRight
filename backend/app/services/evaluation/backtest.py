"""Validation Check 4: rolling-origin plan backtest against most-followed creators.

Each (cutoff, category) cell is one campaign. Strategies see only data dated before the cutoff
and are scored on the creators' actual uploads in ``(cutoff, cutoff + 60d]``.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import REPO_ROOT
from app.schemas.auditor import CreatorAudit
from app.schemas.intel import CreatorPrediction
from app.services.evaluation.baseline import top_followed
from app.services.optimizer.evidence import spend_for
from app.services.optimizer.solver import solve
from app.services.optimizer.types import (
    Candidate,
    InfeasibleError,
    SolverConfig,
    default_min_creators,
)
from app.services.pricing.rate_card import REGIME_BY_LETTER, first_post_price, slot_costs
from app.services.trend_scout.forecaster import WeekPoint, forecast_topic

WINDOW_DAYS = 60
MATURITY_DAYS = 30
STRATEGIES = ("milp_lgbm_cqr", "milp_recent_median", "top_followed_1_post", "top_followed_3_posts")
DISCLAIMER = (
    "Observational historical backtest on subsequent organic posts under simulated prices; it "
    "measures historical allocation efficiency, not causal advertising ROI or sales lift."
)
LIMITATIONS = [
    "Creators need >=5 posts before the cutoff and >=3 in the window. The second condition uses "
    "future information; it applies equally to every strategy but is a survivorship boundary.",
    "View and like counts are crawl-time totals (Oct-Nov 2019), so prior-post features and "
    "training labels include views gained after the cutoff.",
    "YouNiverse has no usable comment counts here: engagement is likes only, and the Auditor's "
    "comment ratio is constant.",
    "Each cell is a single-category campaign, so brand fit is fixed at 1.0 for every creator and "
    "the rising-topic floor is off.",
    "Cells share creators across cutoffs and are not independent, so intervals are likely too "
    "narrow.",
    "Prices are an Indian rate-card simulation applied to English-language channels.",
    "Cells where the default minimum-creator rule is infeasible are skipped, which favours the "
    "plan. sensitivity_all_cells relaxes that rule to 1 creator and scores every cell; report "
    "both.",
    "The YouNiverse subset is rebuilt locally and is not the one behind Checks 1-3; see "
    "dataset_counts.",
]


@dataclass
class Cell:
    cutoff: pd.Timestamp
    category: str
    creators: pd.DataFrame  # creator_id, followers, median_views, prediction, audit
    outcomes: dict[str, list[tuple[int, int]]]
    trend: Any


def _weekly_attention(
    ts: pd.DataFrame, creators: pd.Index, cutoff: pd.Timestamp
) -> list[WeekPoint]:
    """Contemporaneous weekly channel-view growth: no crawl-time counts involved."""
    seen = ts[ts["creator_id"].isin(creators) & (ts["week_start"] < cutoff)]
    weekly = seen.groupby(seen["week_start"].dt.normalize())["delta_views"].median()
    return [
        WeekPoint((w - pd.Timedelta(days=w.weekday())).date(), yt_velocity_index=max(float(v), 0.0))
        for w, v in weekly.dropna().items()
    ]


def _audits(posts: pd.DataFrame, tiers: dict[str, str], cutoff: pd.Timestamp) -> dict[str, Any]:
    from ml.campaign_auditor.isolation_forest import AnomalyScorer
    from ml.campaign_auditor.schemas import CreatorAuditInput

    past = posts[posts["published_at"] < cutoff - pd.Timedelta(days=21)]
    past = past.groupby("creator_id").tail(100)
    items = []
    for cid, g in past.groupby("creator_id"):
        views = g["views_count_clean"].to_numpy(dtype=float)
        eng = g["eng_count_clean"].to_numpy(dtype=float)
        ok = views >= 100
        items.append(
            CreatorAuditInput(
                creator_id=str(cid),
                tier=tiers[str(cid)],
                sample_posts_used=len(g),
                engagement_per_view=float(np.median(eng[ok] / views[ok])) if ok.any() else 0.0,
                comment_to_like_ratio=0.0,
                view_spike_cv=float(views.std() / max(views.mean(), 1.0)),
            )
        )
    scorer = AnomalyScorer().fit(items)
    out = {}
    for item in items:
        reliability, severity, _ = scorer.score(item)
        out[item.creator_id] = CreatorAudit(
            creator_id=item.creator_id,
            reliability_score=reliability,
            anomaly_severity=severity,
            brand_fit_score=1.0,
            safety_pass=True,
        )
    return out


def _followers(ts: pd.DataFrame, cutoff: pd.Timestamp) -> pd.Series:
    seen = ts[ts["week_start"] < cutoff].dropna(subset=["subs"])
    return seen.sort_values("week_start").groupby("creator_id")["subs"].last()


def build_cells(data_dir: Path, artifact: Path, cutoffs: Sequence[str]) -> list[Cell]:
    from ml.influencer_intel.predictor import InfluencerIntelPredictor
    from pipelines.etl.pseudonymize import tier_from_followers

    posts = pd.read_parquet(data_dir / "youniverse_features.parquet")
    ts = pd.read_parquet(data_dir / "youniverse_timeseries.parquet")
    creators = pd.read_parquet(data_dir / "youniverse_creators.parquet").set_index("creator_id")
    posts["published_at"] = pd.to_datetime(posts["published_at"], utc=True)
    ts["week_start"] = pd.to_datetime(ts["week_start"], utc=True)
    posts = posts.sort_values(["creator_id", "published_at", "post_id"]).reset_index(drop=True)
    crawl = pd.to_datetime(posts["crawl_dt"], utc=True).min()
    predictor = InfluencerIntelPredictor.from_artifact(artifact)

    cells = []
    for raw in cutoffs:
        cutoff = pd.Timestamp(raw, tz="UTC")
        end = cutoff + pd.Timedelta(days=WINDOW_DAYS)
        if end > crawl - pd.Timedelta(days=MATURITY_DAYS):
            raise SystemExit(f"window for {raw} is not mature at crawl time")
        past = posts[posts["published_at"] < cutoff]
        future = posts[(posts["published_at"] > cutoff) & (posts["published_at"] <= end)]
        prior_n, future_n = past.groupby("creator_id").size(), future.groupby("creator_id").size()
        active = prior_n[prior_n >= 5].index.intersection(future_n[future_n >= 3].index)
        followers = _followers(ts, cutoff)
        active = active.intersection(followers[followers > 0].index)
        latest = past[past["creator_id"].isin(active)].groupby("creator_id").tail(1)
        assert (latest["published_at"] < cutoff).all(), "leakage: feature row after cutoff"
        preds = {
            p["creator_id"]: CreatorPrediction.model_validate(p)
            for p in predictor.predict_batch(latest, feature_cutoff_at=cutoff.to_pydatetime())
        }
        recent = past[past["creator_id"].isin(active)].groupby("creator_id").tail(20)
        median_views = recent.groupby("creator_id")["views_count_clean"].median()
        median_eng = recent.groupby("creator_id")["eng_count_clean"].median()
        tiers = {
            str(c): t
            if (t := tier_from_followers(int(followers.get(c, 0)))) != "unknown"
            else "micro"
            for c in past["creator_id"].unique()
        }
        audits = _audits(past, tiers, cutoff)
        outcomes = {
            str(c): list(
                zip(
                    g["views_count_clean"].astype(int),
                    g["eng_count_clean"].astype(int),
                    strict=True,
                )
            )
            for c, g in future[future["creator_id"].isin(active)].groupby("creator_id")
        }
        frame = pd.DataFrame(
            {
                "followers": followers.reindex(active),
                "median_views": median_views.reindex(active),
                "median_eng": median_eng.reindex(active),
                "category": creators["primary_topic_slug"].reindex(active),
                "tier": [tiers[str(c)] for c in active],
            },
            index=active,
        )
        frame["prediction"] = [preds[str(c)] for c in active]
        frame["audit"] = [audits.get(str(c)) for c in active]
        frame = frame.dropna(subset=["audit"])
        for category, group in frame.groupby("category"):
            points = _weekly_attention(
                ts, creators.index[creators["primary_topic_slug"] == category], cutoff
            )
            cells.append(
                Cell(
                    cutoff=cutoff,
                    category=str(category),
                    creators=group,
                    outcomes=outcomes,
                    trend=forecast_topic(str(category), points, cutoff.date(), 8),
                )
            )
    return cells


def _candidates(cell: Cell, regime: str, *, naive: bool) -> list[Candidate]:
    out = []
    for cid, r in cell.creators.iterrows():
        price = first_post_price(
            REGIME_BY_LETTER[regime], float(r.followers), float(r.median_views)
        )
        assert price is not None
        pred: CreatorPrediction = r.prediction
        if naive:  # Same optimizer, but the forecast is just the creator's recent median.
            v, e = float(r.median_views), min(float(r.median_eng), float(r.median_views))
            fields = {f"pred_views_{s}": v for s in ("low", "med", "high")}
            fields |= {f"pred_eng_{s}": e for s in ("low", "med", "high")}
            pred = pred.model_copy(update=fields)
        out.append(
            Candidate(
                creator_id=str(cid),
                display_alias=str(cid),
                tier=r.tier,
                followers=int(r.followers),
                slot_costs=slot_costs(price),
                prediction=pred,
                audit=r.audit,
                trend=cell.trend,
            )
        )
    return out


def _realized(cell: Cell, by_id: dict[str, Candidate], posts: dict[str, int]) -> dict[str, float]:
    """Score the first ``x_i`` chronological uploads; every creator has at least three."""
    views = eng = spend = 0
    for cid, n in posts.items():
        spend += spend_for(by_id[cid], n)
        for v, e in cell.outcomes[cid][:n]:
            views, eng = views + int(v), eng + int(e)
    return {
        "creators": len(posts),
        "posts": sum(posts.values()),
        "spend_inr": spend,
        "views": views,
        "engagement": eng,
    }


def run_cell(
    cell: Cell, budget: int, regime: str, min_creators: int | None = None
) -> dict[str, Any] | None:
    pool = _candidates(cell, regime, naive=False)
    by_id = {c.creator_id: c for c in pool}
    cfg = SolverConfig(
        budget_inr=budget,
        min_creators=min_creators or default_min_creators(budget),
        rising_floor=0.0,
    )
    try:
        model = solve(pool, cfg).posts
        naive = solve(_candidates(cell, regime, naive=True), cfg).posts
    except InfeasibleError:
        return None
    ranking = [(c.creator_id, float(c.followers or 0), c.slot_costs) for c in pool]
    picks = {
        "milp_lgbm_cqr": model,
        "milp_recent_median": naive,
        "top_followed_1_post": top_followed(ranking, budget, 1),
        "top_followed_3_posts": top_followed(ranking, budget, 3),
    }
    return {
        "cutoff": cell.cutoff.date().isoformat(),
        "category": cell.category,
        "pool_size": len(pool),
        **{name: _realized(cell, by_id, posts) for name, posts in picks.items()},
    }


def _lift(a: np.ndarray, b: np.ndarray) -> float:
    return float(100 * (a.sum() - b.sum()) / max(b.sum(), 1.0))


def paired_lift(
    cells: list[dict[str, Any]], ours: str, other: str, metric: str, n: int, seed: int
) -> dict[str, float]:
    """Pooled and typical (median-cell) lift, each with a paired bootstrap 95% CI."""
    a = np.array([c[ours][metric] for c in cells], dtype=float)
    b = np.array([c[other][metric] for c in cells], dtype=float)
    ratio = 100 * ((a + 1) / (b + 1) - 1)
    idx = np.random.default_rng(seed).integers(0, len(cells), size=(n, len(cells)))
    pooled = 100 * (a[idx].sum(1) - b[idx].sum(1)) / np.maximum(b[idx].sum(1), 1.0)
    typical = np.median(ratio[idx], axis=1)
    pooled_ci, typical_ci = np.percentile(pooled, [2.5, 97.5]), np.percentile(typical, [2.5, 97.5])
    return {
        "pooled_lift_pct": round(_lift(a, b), 2),
        "pooled_ci95_low": round(float(pooled_ci[0]), 2),
        "pooled_ci95_high": round(float(pooled_ci[1]), 2),
        "median_cell_lift_pct": round(float(np.median(ratio)), 2),
        "median_ci95_low": round(float(typical_ci[0]), 2),
        "median_ci95_high": round(float(typical_ci[1]), 2),
        "win_rate": round(float((a > b).mean()), 4),
    }


def _totals(cells: list[dict[str, Any]], name: str, budget: int) -> dict[str, float]:
    t = {k: sum(c[name][k] for c in cells) for k in ("spend_inr", "views", "engagement", "posts")}
    return {
        **t,
        "budget_utilization_pct": round(100 * t["spend_inr"] / (budget * len(cells)), 2),
        "er_view": round(t["engagement"] / max(t["views"], 1), 5),
        "cpm_inr": round(1000 * t["spend_inr"] / max(t["views"], 1), 2),
        "cpe_inr": round(t["spend_inr"] / max(t["engagement"], 1), 2),
    }


def run(
    cells: list[Cell],
    budgets: Sequence[int],
    regimes: Sequence[str],
    seed: int,
    resamples: int,
    min_creators: int | None = None,
) -> list[dict[str, Any]]:
    scenarios = []
    for budget in budgets:
        for regime in regimes:
            results, skipped = [], []
            for cell in cells:
                r = run_cell(cell, budget, regime, min_creators)
                if r is None:
                    skipped.append(f"{cell.cutoff.date()}/{cell.category}")
                else:
                    results.append(r)
            if not results:
                continue
            comparisons = {
                f"{ours}_vs_{other}": {
                    m: paired_lift(results, ours, other, m, resamples, seed)
                    for m in ("views", "engagement")
                }
                for ours, other in (
                    ("milp_lgbm_cqr", "top_followed_1_post"),
                    ("milp_lgbm_cqr", "top_followed_3_posts"),
                    ("milp_lgbm_cqr", "milp_recent_median"),
                )
            }
            scenarios.append(
                {
                    "budget_inr": budget,
                    "regime": regime,
                    "pricing_regime": REGIME_BY_LETTER[regime],
                    "cells_evaluated": len(results),
                    "cells_skipped_infeasible": skipped,
                    "totals": {s: _totals(results, s, budget) for s in STRATEGIES},
                    "comparisons": comparisons,
                    "cells": results,
                }
            )
    return scenarios


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", choices=["youniverse"], default="youniverse")
    p.add_argument("--cutoffs", default="2018-10-01,2019-01-01,2019-04-01,2019-07-01")
    p.add_argument("--budgets", default="1000000,600000")
    p.add_argument("--regimes", default="A,B,C")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--resamples", type=int, default=1000)
    p.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data/processed")
    p.add_argument(
        "--artifact",
        type=Path,
        default=REPO_ROOT / "ml/influencer_intel/artifacts/youniverse_lgbm_cqr_v1.0.joblib",
    )
    p.add_argument("--out", type=Path, default=REPO_ROOT / "evaluation/validation_check_4.json")
    a = p.parse_args()
    for needed in (a.artifact, a.data_dir / "youniverse_features.parquet"):
        if not needed.exists():
            raise SystemExit(f"Missing {needed}. See docs/DEPLOYMENT.md, 'Reproduce Check 4'.")

    cutoffs = a.cutoffs.split(",")
    # Member 1's artifact trains strictly before 2018-10-01, so no cutoff may precede it.
    if min(cutoffs) < "2018-10-01":
        raise SystemExit("Cutoffs before 2018-10-01 would overlap the model's training data.")
    cells = build_cells(a.data_dir, a.artifact, cutoffs)
    budgets = [int(b) for b in a.budgets.split(",")]
    scenarios = run(cells, budgets, a.regimes.split(","), a.seed, a.resamples)
    sensitivity = [
        {k: v for k, v in s.items() if k != "cells"}
        for s in run(cells, budgets, a.regimes.split(","), a.seed, a.resamples, min_creators=1)
    ]
    counts = pd.read_parquet(a.data_dir / "youniverse_features.parquet", columns=["creator_id"])
    out = {
        "check": "validation_check_4_plan_backtest",
        "dataset": "YouNiverse v1.1 (CC BY 4.0)",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "dataset_counts": {
            "posts": len(counts),
            "creators": int(counts["creator_id"].nunique()),
            "cells": len(cells),
        },
        "model_train_cutoff": "2018-10-01",
        "window_days": WINDOW_DAYS,
        "seed": a.seed,
        "bootstrap_resamples": a.resamples,
        "pricing_is_simulated": True,
        "disclaimer": DISCLAIMER,
        "limitations": LIMITATIONS,
        "scenarios": scenarios,
        "sensitivity_all_cells": {"min_creators": 1, "scenarios": sensitivity},
    }
    a.out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for label, s in [("default", s) for s in scenarios] + [("all-cells", s) for s in sensitivity]:
        for name, metrics in s["comparisons"].items():
            v, e = metrics["views"], metrics["engagement"]
            print(
                f"{label:<9} Rs {s['budget_inr']:>9,} {s['regime']} n={s['cells_evaluated']:>2} "
                f"{name}: "
                f"views {v['pooled_lift_pct']:+.0f}% [{v['pooled_ci95_low']:+.0f}, "
                f"{v['pooled_ci95_high']:+.0f}] med {v['median_cell_lift_pct']:+.0f}% "
                f"win {v['win_rate']:.0%} | eng {e['pooled_lift_pct']:+.0f}%"
            )


if __name__ == "__main__":
    main()
