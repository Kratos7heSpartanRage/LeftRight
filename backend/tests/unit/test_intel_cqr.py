"""Unit tests for LightGBM + MAPIE CQR calibration (Check 3) and Contract A adapter."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from backend.app.adapters.intel_local import IntelLocalAdapter
from ml.influencer_intel.train_baseline import YT_IN_FEATURE_COLUMNS
from ml.influencer_intel.train_cqr import MODEL_VERSION, run_check3_benchmark


def _synthetic_feature_df(n: int = 240) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    views = rng.integers(500, 100_000, size=n)
    eng = (views * rng.uniform(0.02, 0.09, size=n)).astype(int)
    return pd.DataFrame(
        {
            "creator_id": [f"cr_in_{i % 6:03d}" for i in range(n)],
            "published_at": pd.date_range("2024-01-01", periods=n, freq="2D", tz="UTC"),
            "content_format": ["short" if i % 3 == 0 else "long_form" for i in range(n)],
            "topic_slug": ["beauty_skincare" if i % 2 == 0 else "campus_lifestyle" for i in range(n)],
            "prior_posts_count": np.arange(n) // 6,
            "rolling_views_med_5": views * 0.9,
            "rolling_views_iqr_5": views * 0.25,
            "rolling_views_med_20": views * 0.85,
            "rolling_views_iqr_20": views * 0.3,
            "rolling_eng_med_5": eng * 0.9,
            "rolling_eng_med_20": eng * 0.85,
            "rolling_er_med_5": np.full(n, 0.05),
            "days_since_prev_post": np.full(n, 2.0),
            "format_is_short": [1 if i % 3 == 0 else 0 for i in range(n)],
            "duration_sec": [45 if i % 3 == 0 else 400 for i in range(n)],
            "publish_hour_utc": rng.integers(0, 24, size=n),
            "publish_dow_utc": rng.integers(0, 7, size=n),
            "title_len": rng.integers(15, 60, size=n),
            "log1p_views": np.log1p(views),
            "log1p_eng": np.log1p(eng),
        }
    )


def test_cqr_training_and_contract_a_invariants(tmp_path: Path) -> None:
    df = _synthetic_feature_df(240)
    res = run_check3_benchmark(
        df=df,
        feature_cols=YT_IN_FEATURE_COLUMNS,
        dataset_name="synth",
        cutoff_iso=None,
        artifact_dir=tmp_path,
    )
    assert res["views_calibration"]["overall"]["picp_coverage"] > 0.0
    assert res["engagement_calibration"]["overall"]["picp_coverage"] > 0.0

    artifact = tmp_path / f"synth_{MODEL_VERSION}.joblib"
    assert artifact.exists()

    feat_path = tmp_path / "feat.parquet"
    df.to_parquet(feat_path, index=False)

    adapter = IntelLocalAdapter(artifact_path=artifact, features_path=feat_path)
    preds = adapter.predict(
        creator_ids=["cr_in_000", "cr_in_001"],
        feature_cutoff_at=datetime(2025, 6, 1, tzinfo=UTC),
    )
    assert len(preds) == 2
    for p in preds:
        assert 0.0 <= p["pred_views_low"] <= p["pred_views_med"] <= p["pred_views_high"]
        assert 0.0 <= p["pred_eng_low"] <= p["pred_eng_med"] <= p["pred_eng_high"]
        assert p["pred_eng_med"] <= p["pred_views_med"]
        assert 0.0 <= p["uncertainty_score"] <= 10.0
        assert p["model_version"] == MODEL_VERSION
        assert len(p["top_feature_drivers"]) == 3
        assert p["sample_posts_used"] >= 0
