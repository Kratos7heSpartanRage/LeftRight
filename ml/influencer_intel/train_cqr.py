"""LightGBM Quantile + MAPIE CQR trainer & Validation Check 3 (80% Calibration).

Fits LightGBM quantile regressors (alpha=0.10, 0.50, 0.90) on a strict temporal
training split, conformalizes them with MAPIE ConformalizedQuantileRegressor on a
strict temporal calibration split (confidence_level=0.80), and evaluates empirical
coverage (PICP), relative interval width, and slice-level failure modes on the
held-out temporal test split.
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
from mapie.regression import ConformalizedQuantileRegressor
from sklearn.preprocessing import OrdinalEncoder

from ml.influencer_intel.features import CAUSAL_FEATURE_COLUMNS
from ml.influencer_intel.train_baseline import (
    YT_IN_FEATURE_COLUMNS,
    evaluate_predictions,
    make_temporal_split,
)

MODEL_VERSION = "lgbm_cqr_v1.0"


@dataclass
class CQRTargetModel:
    """Calibrated quantile + CQR bundle for a single target (views or engagement)."""

    q10: lgb.LGBMRegressor
    q50: lgb.LGBMRegressor
    q90: lgb.LGBMRegressor
    cqr: ConformalizedQuantileRegressor


@dataclass
class CQRModelBundle:
    """Full Influencer Intel artifact bundle for Contract A inference."""

    model_version: str
    dataset_name: str
    feature_columns: list[str]
    topic_encoder: OrdinalEncoder
    views_model: CQRTargetModel
    eng_model: CQRTargetModel
    trained_at_utc: str


def encode_features(
    df: pd.DataFrame,
    feature_cols: list[str],
    encoder: OrdinalEncoder | None = None,
    fit: bool = False,
) -> tuple[np.ndarray, list[str], OrdinalEncoder]:
    """Build numeric numpy matrix with ordinal-encoded topic_slug."""
    X = df[feature_cols].copy()
    topics = df["topic_slug"].fillna("general").astype(str).to_numpy().reshape(-1, 1)
    if encoder is None:
        encoder = OrdinalEncoder(
            handle_unknown="use_encoded_value",
            unknown_value=-1,
            encoded_missing_value=-1,
        )
    if fit:
        topic_codes = encoder.fit_transform(topics).ravel()
    else:
        topic_codes = encoder.transform(topics).ravel()
    X["topic_code"] = topic_codes
    col_names = list(X.columns)
    return X.to_numpy(dtype=np.float64), col_names, encoder


def _fit_quantile_lgbm(
    X: np.ndarray,
    y: np.ndarray,
    alpha: float,
    seed: int = 42,
) -> lgb.LGBMRegressor:
    model = lgb.LGBMRegressor(
        objective="quantile",
        alpha=alpha,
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
    model.fit(X, y)
    return model


def fit_cqr_target(
    X_fit: np.ndarray,
    y_fit: np.ndarray,
    X_cal: np.ndarray,
    y_cal: np.ndarray,
    confidence_level: float = 0.80,
    seed: int = 42,
) -> CQRTargetModel:
    """Fit q10/q50/q90 LightGBM models and conformalize with MAPIE CQR."""
    q10 = _fit_quantile_lgbm(X_fit, y_fit, alpha=0.10, seed=seed)
    q50 = _fit_quantile_lgbm(X_fit, y_fit, alpha=0.50, seed=seed)
    q90 = _fit_quantile_lgbm(X_fit, y_fit, alpha=0.90, seed=seed)

    cqr = ConformalizedQuantileRegressor(
        estimator=[q10, q90, q50],
        confidence_level=confidence_level,
        prefit=True,
    )
    cqr.conformalize(X_cal, y_cal)
    return CQRTargetModel(q10=q10, q50=q50, q90=q90, cqr=cqr)


def predict_cqr_intervals_raw(
    target_model: CQRTargetModel,
    X: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Predict calibrated [low, med, high] on original raw scale (expm1) with monotonicity."""
    y_med_log, y_pis_log = target_model.cqr.predict_interval(X)
    low_log = np.clip(y_pis_log[:, 0, 0], 0.0, None)
    high_log = np.clip(y_pis_log[:, 1, 0], 0.0, None)
    med_log = np.clip(y_med_log, 0.0, None)

    # Enforce low <= med <= high
    low_log = np.minimum(low_log, med_log)
    high_log = np.maximum(high_log, med_log)

    low_raw = np.clip(np.expm1(low_log), 0.0, None)
    med_raw = np.clip(np.expm1(med_log), 0.0, None)
    high_raw = np.clip(np.expm1(high_log), 0.0, None)
    return low_raw, med_raw, high_raw


def compute_interval_metrics(
    y_true_raw: np.ndarray,
    low: np.ndarray,
    med: np.ndarray,
    high: np.ndarray,
) -> dict[str, float]:
    """Compute PICP coverage and relative interval width."""
    covered = (y_true_raw >= low) & (y_true_raw <= high)
    rel_width = (high - low) / np.maximum(med, 1.0)
    return {
        "n": int(len(y_true_raw)),
        "picp_coverage": float(np.mean(covered)) if len(y_true_raw) else 0.0,
        "mean_rel_width": float(np.mean(rel_width)) if len(y_true_raw) else 0.0,
        "median_rel_width": float(np.median(rel_width)) if len(y_true_raw) else 0.0,
    }


def _slice_breakdown(
    test_df: pd.DataFrame,
    y_true_raw: np.ndarray,
    low: np.ndarray,
    med: np.ndarray,
    high: np.ndarray,
    group_col: str,
) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    if group_col not in test_df.columns:
        return out
    for val, idx in test_df.groupby(group_col, dropna=False).groups.items():
        idx_arr = np.asarray(list(idx), dtype=int)
        out[str(val)] = compute_interval_metrics(
            y_true_raw[idx_arr], low[idx_arr], med[idx_arr], high[idx_arr]
        )
    return out


def run_check3_benchmark(
    df: pd.DataFrame,
    feature_cols: list[str],
    dataset_name: str,
    cutoff_iso: str | None,
    creators_df: pd.DataFrame | None = None,
    artifact_dir: Path | None = None,
    cal_frac_of_train: float = 0.25,
    seed: int = 42,
) -> dict[str, Any]:
    """Train CQR models on train/cal temporal split and evaluate Check 3 on test split."""
    split = make_temporal_split(df, cutoff_iso=cutoff_iso)
    train_all = split.train.sort_values("published_at").reset_index(drop=True)
    cal_idx = int(len(train_all) * (1.0 - cal_frac_of_train))
    train_fit = train_all.iloc[:cal_idx].reset_index(drop=True)
    cal_df = train_all.iloc[cal_idx:].reset_index(drop=True)
    test_df = split.test.copy()

    if creators_df is not None and "tier" in creators_df.columns:
        tier_map = creators_df.set_index("creator_id")["tier"].to_dict()
        test_df["tier"] = test_df["creator_id"].map(tier_map).fillna("unknown")
    else:
        test_df["tier"] = "unknown"

    test_df["cold_start_slice"] = np.where(
        test_df["prior_posts_count"] < 5, "cold_start_lt5", "established_gte5"
    )

    X_fit, col_names, encoder = encode_features(train_fit, feature_cols, fit=True)
    X_cal, _, _ = encode_features(cal_df, feature_cols, encoder=encoder, fit=False)
    X_test, _, _ = encode_features(test_df, feature_cols, encoder=encoder, fit=False)

    views_model = fit_cqr_target(
        X_fit, train_fit["log1p_views"].to_numpy(),
        X_cal, cal_df["log1p_views"].to_numpy(),
        confidence_level=0.80, seed=seed,
    )
    eng_model = fit_cqr_target(
        X_fit, train_fit["log1p_eng"].to_numpy(),
        X_cal, cal_df["log1p_eng"].to_numpy(),
        confidence_level=0.80, seed=seed,
    )

    v_low, v_med, v_high = predict_cqr_intervals_raw(views_model, X_test)
    e_low, e_med, e_high = predict_cqr_intervals_raw(eng_model, X_test)

    # Enforce cross-target consistency: engagement <= views
    e_low = np.minimum(e_low, v_low)
    e_med = np.minimum(e_med, v_med)
    e_high = np.minimum(e_high, v_high)

    y_views_raw = np.expm1(test_df["log1p_views"].to_numpy())
    y_eng_raw = np.expm1(test_df["log1p_eng"].to_numpy())

    views_overall = compute_interval_metrics(y_views_raw, v_low, v_med, v_high)
    eng_overall = compute_interval_metrics(y_eng_raw, e_low, e_med, e_high)

    views_by_tier = _slice_breakdown(test_df, y_views_raw, v_low, v_med, v_high, "tier")
    views_by_format = _slice_breakdown(test_df, y_views_raw, v_low, v_med, v_high, "content_format")
    views_by_cold = _slice_breakdown(test_df, y_views_raw, v_low, v_med, v_high, "cold_start_slice")

    eng_by_tier = _slice_breakdown(test_df, y_eng_raw, e_low, e_med, e_high, "tier")
    eng_by_format = _slice_breakdown(test_df, y_eng_raw, e_low, e_med, e_high, "content_format")

    failure_slices: list[dict[str, Any]] = []
    for group_name, slices in [
        ("views_tier", views_by_tier),
        ("views_format", views_by_format),
        ("views_cold_start", views_by_cold),
        ("eng_tier", eng_by_tier),
        ("eng_format", eng_by_format),
    ]:
        for s_name, m in slices.items():
            if m["n"] >= 20 and (m["picp_coverage"] < 0.72 or m["picp_coverage"] > 0.90 or m["median_rel_width"] > 3.0):
                failure_slices.append(
                    {
                        "slice": f"{group_name}:{s_name}",
                        "n": m["n"],
                        "picp_coverage": round(m["picp_coverage"], 4),
                        "median_rel_width": round(m["median_rel_width"], 4),
                    }
                )

    bundle = CQRModelBundle(
        model_version=MODEL_VERSION,
        dataset_name=dataset_name,
        feature_columns=col_names,
        topic_encoder=encoder,
        views_model=views_model,
        eng_model=eng_model,
        trained_at_utc=datetime.now(UTC).isoformat(),
    )
    if artifact_dir is not None:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(bundle, artifact_dir / f"{dataset_name}_{MODEL_VERSION}.joblib")

    return {
        "dataset": dataset_name,
        "model_version": MODEL_VERSION,
        "cutoff_utc": split.cutoff_iso,
        "train_fit_rows": int(len(train_fit)),
        "cal_rows": int(len(cal_df)),
        "test_rows": int(len(test_df)),
        "target_coverage": 0.80,
        "views_point_metrics": evaluate_predictions(test_df["log1p_views"].to_numpy(), np.log1p(v_med)),
        "eng_point_metrics": evaluate_predictions(test_df["log1p_eng"].to_numpy(), np.log1p(e_med)),
        "views_calibration": {
            "overall": views_overall,
            "by_tier": views_by_tier,
            "by_format": views_by_format,
            "by_cold_start": views_by_cold,
        },
        "engagement_calibration": {
            "overall": eng_overall,
            "by_tier": eng_by_tier,
            "by_format": eng_by_format,
        },
        "honest_failure_slices": failure_slices,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train LightGBM + MAPIE CQR & run Check 3.")
    parser.add_argument("--data-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--eval-out", type=Path, default=Path("evaluation/validation_check_3.json"))
    parser.add_argument("--artifact-dir", type=Path, default=Path("ml/influencer_intel/artifacts"))
    parser.add_argument("--youniverse-cutoff", type=str, default="2018-10-01T00:00:00+00:00")
    args = parser.parse_args()

    results: dict[str, Any] = {
        "check": "validation_check_3_confidence_calibration",
        "model_version": MODEL_VERSION,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "benchmarks": {},
    }

    yn_path = args.data_dir / "youniverse_features.parquet"
    yn_cr_path = args.data_dir / "youniverse_creators.parquet"
    if yn_path.exists():
        yn_df = pd.read_parquet(yn_path)
        yn_cr = pd.read_parquet(yn_cr_path) if yn_cr_path.exists() else None
        results["benchmarks"]["youniverse_v1_1"] = run_check3_benchmark(
            df=yn_df,
            feature_cols=CAUSAL_FEATURE_COLUMNS,
            dataset_name="youniverse",
            cutoff_iso=args.youniverse_cutoff,
            creators_df=yn_cr,
            artifact_dir=args.artifact_dir,
        )

    yt_path = args.data_dir / "youtube_in_features.parquet"
    yt_cr_path = args.data_dir / "youtube_in_creators.parquet"
    if yt_path.exists():
        yt_df = pd.read_parquet(yt_path)
        yt_cr = pd.read_parquet(yt_cr_path) if yt_cr_path.exists() else None
        results["benchmarks"]["youtube_india_api"] = run_check3_benchmark(
            df=yt_df,
            feature_cols=YT_IN_FEATURE_COLUMNS,
            dataset_name="youtube_in",
            cutoff_iso=None,
            creators_df=yt_cr,
            artifact_dir=args.artifact_dir,
        )

    args.eval_out.parent.mkdir(parents=True, exist_ok=True)
    args.eval_out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved Check 3 results -> {args.eval_out}")
    for name, b in results["benchmarks"].items():
        vo = b["views_calibration"]["overall"]
        eo = b["engagement_calibration"]["overall"]
        print(
            f"[{name}] Views PICP={vo['picp_coverage']*100:.2f}% (med_rel_w={vo['median_rel_width']:.2f}) | "
            f"Eng PICP={eo['picp_coverage']*100:.2f}% (med_rel_w={eo['median_rel_width']:.2f}) | "
            f"failure_slices={len(b['honest_failure_slices'])}"
        )


if __name__ == "__main__":
    main()
