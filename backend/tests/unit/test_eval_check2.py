"""Unit tests for Validation Check 2 (Recent Median + mocked LLM baseline)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.influencer_intel.eval_check2 import (
    build_prepost_prompt_items,
    predict_recent_median_baseline,
    run_check2_for_dataset,
)
from ml.influencer_intel.bundle import CQRModelBundle
from ml.influencer_intel.train_baseline import YT_IN_FEATURE_COLUMNS
from ml.influencer_intel.train_cqr import encode_features, fit_cqr_target


def _make_df(n: int = 120) -> pd.DataFrame:
    rng = np.random.default_rng(11)
    views = rng.integers(1000, 50_000, size=n)
    eng = (views * 0.05).astype(int)
    return pd.DataFrame(
        {
            "creator_id": [f"cr_{i % 4}" for i in range(n)],
            "published_at": pd.date_range("2024-01-01", periods=n, freq="2D", tz="UTC"),
            "content_format": ["long_form"] * n,
            "topic_slug": ["beauty_skincare"] * n,
            "title": [f"Video {i}" for i in range(n)],
            "prior_posts_count": np.arange(n) // 4,
            "rolling_views_med_5": views * 0.9,
            "rolling_views_iqr_5": views * 0.2,
            "rolling_views_med_20": views * 0.85,
            "rolling_views_iqr_20": views * 0.25,
            "rolling_eng_med_5": eng * 0.9,
            "rolling_eng_med_20": eng * 0.85,
            "rolling_er_med_5": np.full(n, 0.05),
            "days_since_prev_post": np.full(n, 2.0),
            "format_is_short": np.zeros(n, dtype=int),
            "duration_sec": np.full(n, 300),
            "publish_hour_utc": np.full(n, 12),
            "publish_dow_utc": np.full(n, 2),
            "title_len": np.full(n, 10),
            "log1p_views": np.log1p(views),
            "log1p_eng": np.log1p(eng),
        }
    )


def test_check2_recent_median_and_mocked_llm() -> None:
    df = _make_df(120)
    train_df = df.iloc[:80]
    X_fit, cols, enc = encode_features(train_df.iloc[:60], YT_IN_FEATURE_COLUMNS, fit=True)
    X_cal, _, _ = encode_features(train_df.iloc[60:], YT_IN_FEATURE_COLUMNS, encoder=enc, fit=False)

    vm = fit_cqr_target(X_fit, train_df.iloc[:60]["log1p_views"].to_numpy(), X_cal, train_df.iloc[60:]["log1p_views"].to_numpy())
    em = fit_cqr_target(X_fit, train_df.iloc[:60]["log1p_eng"].to_numpy(), X_cal, train_df.iloc[60:]["log1p_eng"].to_numpy())
    bundle = CQRModelBundle("lgbm_cqr_v1.0", "synth", cols, enc, vm, em, "2026-12-29T00:00:00+00:00")

    def fake_llm(items):
        return {it["post_idx"]: (10000.0, 500.0) for it in items}

    res = run_check2_for_dataset(
        df=df,
        bundle=bundle,
        cutoff_iso=None,
        include_subs=False,
        llm_caller=fake_llm,
        llm_model_name="mock-gemini",
        llm_sample_n=20,
        llm_batch_size=10,
    )
    sc = res["stratified_llm_comparison"]
    assert sc["skipped"] is False
    assert sc["n_sample"] == 20
    assert "baseline_a_recent_median" in sc
    assert "baseline_b_llm_guess" in sc

    # Verify prompt items omit subs when include_subs=False and contain no future targets
    items = build_prepost_prompt_items(df.head(2), include_subs=False)
    assert "subs_at_publish" not in items[0]
    assert "views_count" not in items[0]

    rv, re_ = predict_recent_median_baseline(df.head(5), 5000.0, 250.0)
    assert (re_ <= rv).all()
