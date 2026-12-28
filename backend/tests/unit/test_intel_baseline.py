"""Unit tests for baseline LightGBM median trainer & Check 1 temporal split."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.influencer_intel.train_baseline import (
    YT_IN_FEATURE_COLUMNS,
    enforce_prediction_invariants,
    make_temporal_split,
    run_check1_benchmark,
)


def test_temporal_split_strict_ordering() -> None:
    df = pd.DataFrame(
        {
            "creator_id": ["cr_1"] * 10,
            "published_at": pd.date_range("2025-01-01", periods=10, freq="7D", tz="UTC"),
        }
    )
    split = make_temporal_split(df, cutoff_iso="2025-02-01T00:00:00+00:00")
    assert split.train["published_at"].max() < split.test["published_at"].min()
    assert len(split.train) + len(split.test) == 10


def test_enforce_prediction_invariants() -> None:
    views = np.array([-1.0, 5.0, 8.0])
    eng = np.array([2.0, 6.0, 3.0])
    v_out, e_out = enforce_prediction_invariants(views, eng)
    assert (v_out >= 0.0).all()
    assert (e_out >= 0.0).all()
    assert (e_out <= v_out).all()


def test_run_check1_benchmark_smoke() -> None:
    rng = np.random.default_rng(42)
    n = 120
    views = rng.integers(500, 50_000, size=n)
    eng = (views * rng.uniform(0.02, 0.08, size=n)).astype(int)
    df = pd.DataFrame(
        {
            "creator_id": [f"cr_{i % 5}" for i in range(n)],
            "published_at": pd.date_range("2024-01-01", periods=n, freq="2D", tz="UTC"),
            "topic_slug": ["beauty_skincare"] * n,
            "prior_posts_count": np.arange(n),
            "rolling_views_med_5": views * 0.9,
            "rolling_views_iqr_5": views * 0.2,
            "rolling_views_med_20": views * 0.85,
            "rolling_views_iqr_20": views * 0.25,
            "rolling_eng_med_5": eng * 0.9,
            "rolling_eng_med_20": eng * 0.85,
            "rolling_er_med_5": np.full(n, 0.05),
            "days_since_prev_post": np.full(n, 2.0),
            "format_is_short": rng.integers(0, 2, size=n),
            "duration_sec": rng.integers(20, 600, size=n),
            "publish_hour_utc": rng.integers(0, 24, size=n),
            "publish_dow_utc": rng.integers(0, 7, size=n),
            "title_len": rng.integers(15, 60, size=n),
            "log1p_views": np.log1p(views),
            "log1p_eng": np.log1p(eng),
        }
    )
    res = run_check1_benchmark(
        df=df,
        feature_cols=YT_IN_FEATURE_COLUMNS,
        dataset_name="synthetic",
        cutoff_iso=None,
        disclosure="Synthetic smoke test",
    )
    assert res["train_rows"] > 0 and res["test_rows"] > 0
    assert res["views_metrics"]["log_mae"] >= 0.0
    assert res["engagement_metrics"]["spearman_r"] >= -1.0
