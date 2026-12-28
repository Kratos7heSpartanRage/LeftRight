"""Baseline LightGBM median model & Validation Check 1 (Temporal Split).

Trains LightGBM quantile(alpha=0.50) models for log1p(views) and log1p(engagement)
on a strict temporal split (train < cutoff <= test) and records Check 1 metrics
on both YouNiverse v1.1 (with causal subscriber lags) and Indian YouTube API v3
(without subscriberCount, explicitly disclosed).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from ml.influencer_intel.features import CAUSAL_FEATURE_COLUMNS

YT_IN_FEATURE_COLUMNS = [
    c
    for c in CAUSAL_FEATURE_COLUMNS
    if c not in ("subs_at_publish", "delta_subs_4w", "ts_activity")
]


@dataclass(frozen=True)
class TemporalSplit:
    train: pd.DataFrame
    test: pd.DataFrame
    cutoff_iso: str


def make_temporal_split(
    df: pd.DataFrame,
    cutoff_iso: str | None = None,
    train_frac: float = 0.80,
) -> TemporalSplit:
    """Split dataframe strictly by published_at (train < cutoff <= test)."""
    data = df.copy()
    data["published_at"] = pd.to_datetime(data["published_at"], utc=True)
    data = data.sort_values("published_at").reset_index(drop=True)

    if cutoff_iso is not None:
        cutoff = pd.Timestamp(cutoff_iso)
        if cutoff.tzinfo is None:
            cutoff = cutoff.tz_localize(UTC)
    else:
        cutoff = data["published_at"].quantile(train_frac)

    train = data[data["published_at"] < cutoff].reset_index(drop=True)
    test = data[data["published_at"] >= cutoff].reset_index(drop=True)
    if train.empty or test.empty:
        raise ValueError(
            f"Temporal split at {cutoff.isoformat()} produced empty partition: "
            f"train={len(train)}, test={len(test)}"
        )
    return TemporalSplit(train=train, test=test, cutoff_iso=cutoff.isoformat())


def _prepare_X(df: pd.DataFrame, feature_cols: list[str]) -> pd.DataFrame:
    X = df[feature_cols].copy()
    if "topic_slug" in df.columns and "topic_slug" not in X.columns:
        X["topic_slug"] = df["topic_slug"].fillna("general").astype("category")
    return X


def train_lgbm_median(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    seed: int = 42,
) -> lgb.LGBMRegressor:
    """Train a LightGBM median (L1 / alpha=0.50 quantile) regressor."""
    model = lgb.LGBMRegressor(
        objective="quantile",
        alpha=0.50,
        n_estimators=400,
        learning_rate=0.05,
        num_leaves=31,
        min_child_samples=30,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=seed,
        n_jobs=-1,
        verbose=-1,
    )
    model.fit(X_train, y_train)
    return model


def evaluate_predictions(y_true_log: np.ndarray, y_pred_log: np.ndarray) -> dict[str, float]:
    """Compute Check 1 metrics on both log1p and back-transformed raw scales."""
    y_pred_log_clipped = np.clip(y_pred_log, 0.0, None)
    y_true_raw = np.expm1(y_true_log)
    y_pred_raw = np.clip(np.expm1(y_pred_log_clipped), 0.0, None)

    corr = spearmanr(y_true_raw, y_pred_raw).statistic
    return {
        "log_mae": float(mean_absolute_error(y_true_log, y_pred_log_clipped)),
        "log_rmse": float(root_mean_squared_error(y_true_log, y_pred_log_clipped)),
        "mae": float(mean_absolute_error(y_true_raw, y_pred_raw)),
        "rmse": float(root_mean_squared_error(y_true_raw, y_pred_raw)),
        "spearman_r": float(0.0 if np.isnan(corr) else corr),
    }


def enforce_prediction_invariants(
    pred_views_log: np.ndarray,
    pred_eng_log: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Ensure non-negative predictions and pred_eng <= pred_views."""
    views_c = np.clip(pred_views_log, 0.0, None)
    eng_c = np.minimum(np.clip(pred_eng_log, 0.0, None), views_c)
    return views_c, eng_c


def run_check1_benchmark(
    df: pd.DataFrame,
    feature_cols: list[str],
    dataset_name: str,
    cutoff_iso: str | None,
    disclosure: str,
    artifact_dir: Path | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Run temporal split, train median LightGBM for views & engagement, return Check 1 dict."""
    split = make_temporal_split(df, cutoff_iso=cutoff_iso)
    X_train = _prepare_X(split.train, feature_cols)
    X_test = _prepare_X(split.test, feature_cols)

    views_model = train_lgbm_median(X_train, split.train["log1p_views"].to_numpy(), seed=seed)
    eng_model = train_lgbm_median(X_train, split.train["log1p_eng"].to_numpy(), seed=seed)

    pred_views_log, pred_eng_log = enforce_prediction_invariants(
        views_model.predict(X_test),
        eng_model.predict(X_test),
    )

    views_metrics = evaluate_predictions(split.test["log1p_views"].to_numpy(), pred_views_log)
    eng_metrics = evaluate_predictions(split.test["log1p_eng"].to_numpy(), pred_eng_log)

    # Top feature importances (gain)
    importances = sorted(
        zip(X_train.columns.tolist(), views_model.booster_.feature_importance(importance_type="gain").tolist()),
        key=lambda x: x[1],
        reverse=True,
    )

    if artifact_dir is not None:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(views_model, artifact_dir / f"{dataset_name}_views_median.joblib")
        joblib.dump(eng_model, artifact_dir / f"{dataset_name}_eng_median.joblib")

    return {
        "dataset": dataset_name,
        "cutoff_utc": split.cutoff_iso,
        "train_rows": int(len(split.train)),
        "test_rows": int(len(split.test)),
        "train_creators": int(split.train["creator_id"].nunique()),
        "test_creators": int(split.test["creator_id"].nunique()),
        "train_date_range": [
            split.train["published_at"].min().isoformat(),
            split.train["published_at"].max().isoformat(),
        ],
        "test_date_range": [
            split.test["published_at"].min().isoformat(),
            split.test["published_at"].max().isoformat(),
        ],
        "feature_columns": X_train.columns.tolist(),
        "disclosure": disclosure,
        "views_metrics": views_metrics,
        "engagement_metrics": eng_metrics,
        "top_views_features": [
            {"feature": f, "gain": round(float(g), 2)} for f, g in importances[:5]
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train baseline LightGBM median models & run Check 1.")
    parser.add_argument("--data-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--eval-out", type=Path, default=Path("evaluation/validation_check_1.json"))
    parser.add_argument("--artifact-dir", type=Path, default=Path("ml/influencer_intel/artifacts"))
    parser.add_argument("--youniverse-cutoff", type=str, default="2018-10-01T00:00:00+00:00")
    args = parser.parse_args()

    results: dict[str, Any] = {
        "check": "validation_check_1_temporal_split",
        "model_family": "lightgbm_quantile_median_baseline",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "benchmarks": {},
    }

    yn_path = args.data_dir / "youniverse_features.parquet"
    if yn_path.exists():
        yn_df = pd.read_parquet(yn_path)
        results["benchmarks"]["youniverse_v1_1"] = run_check1_benchmark(
            df=yn_df,
            feature_cols=CAUSAL_FEATURE_COLUMNS,
            dataset_name="youniverse",
            cutoff_iso=args.youniverse_cutoff,
            disclosure=(
                "Primary leakage-free benchmark. Weekly subscriber counts (subs_at_publish, delta_subs_4w) "
                "are joined strictly at week_start < published_at. Engagement target on YouNiverse is likes_count."
            ),
            artifact_dir=args.artifact_dir,
        )

    yt_path = args.data_dir / "youtube_in_features.parquet"
    if yt_path.exists():
        yt_df = pd.read_parquet(yt_path)
        results["benchmarks"]["youtube_india_api"] = run_check1_benchmark(
            df=yt_df,
            feature_cols=YT_IN_FEATURE_COLUMNS,
            dataset_name="youtube_in",
            cutoff_iso=None,  # 80/20 temporal split
            disclosure=(
                "Live YouTube Data API v3 returns only current subscriberCount; therefore subs_at_publish, "
                "delta_subs_4w, and ts_activity are explicitly excluded from features to prevent look-ahead leakage."
            ),
            artifact_dir=args.artifact_dir,
        )

    args.eval_out.parent.mkdir(parents=True, exist_ok=True)
    args.eval_out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved Check 1 results -> {args.eval_out}")
    for name, b in results["benchmarks"].items():
        vm = b["views_metrics"]
        em = b["engagement_metrics"]
        print(
            f"[{name}] train={b['train_rows']:,} test={b['test_rows']:,} | "
            f"Views log_mae={vm['log_mae']:.4f} spearman={vm['spearman_r']:.4f} | "
            f"Eng log_mae={em['log_mae']:.4f} spearman={em['spearman_r']:.4f}"
        )


if __name__ == "__main__":
    main()
