"""Leakage unit assertions for Influencer Intel causal lag-feature engineering."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ml.influencer_intel.features import (
    CAUSAL_FEATURE_COLUMNS,
    build_youniverse_features,
    build_youtube_in_features,
)


def _sample_posts() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "post_id": "p1",
                "creator_id": "cr_yn_0001",
                "published_at": "2019-06-05T10:00:00+00:00",
                "content_format": "long_form",
                "duration_sec": 300,
                "topic_slug": "howto_style",
                "title": "Post 1",
                "views_count": 1000,
                "likes_count": 100,
                "comments_count": 10,
            },
            {
                "post_id": "p2",
                "creator_id": "cr_yn_0001",
                "published_at": "2019-06-12T10:00:00+00:00",
                "content_format": "short",
                "duration_sec": 45,
                "topic_slug": "howto_style",
                "title": "Post 2",
                "views_count": 5000,
                "likes_count": 500,
                "comments_count": 50,
            },
            {
                "post_id": "p3",
                "creator_id": "cr_yn_0001",
                "published_at": "2019-06-19T10:00:00+00:00",
                "content_format": "long_form",
                "duration_sec": 420,
                "topic_slug": "howto_style",
                "title": "Post 3",
                "views_count": 900000,
                "likes_count": 90000,
                "comments_count": 9000,
            },
        ]
    )


def test_zero_self_or_future_leakage_invariance() -> None:
    posts = _sample_posts()
    ts = pd.DataFrame(
        [
            {"creator_id": "cr_yn_0001", "week_start": "2019-06-03T00:00:00+00:00", "subs": 10000, "delta_subs": 200, "activity": 1},
            {"creator_id": "cr_yn_0001", "week_start": "2019-06-12T10:00:00+00:00", "subs": 12000, "delta_subs": 2000, "activity": 1},
            {"creator_id": "cr_yn_0001", "week_start": "2019-06-17T00:00:00+00:00", "subs": 15000, "delta_subs": 3000, "activity": 1},
        ]
    )

    f_orig = build_youniverse_features(posts, ts)

    # First post has zero prior posts -> rolling features must be NaN
    assert f_orig.loc[0, "prior_posts_count"] == 0
    assert pd.isna(f_orig.loc[0, "rolling_views_med_5"])
    assert pd.isna(f_orig.loc[0, "days_since_prev_post"])

    # Exact-timestamp timeseries row (2019-06-12T10:00:00) must NOT match p2 (allow_exact_matches=False)
    assert f_orig.loc[1, "matched_week_start"] == pd.Timestamp("2019-06-03T00:00:00+00:00")
    assert f_orig.loc[1, "subs_at_publish"] == 10000

    # Strict inequality across all matched rows
    matched = f_orig["matched_week_start"].notna()
    assert (f_orig.loc[matched, "matched_week_start"] < f_orig.loc[matched, "published_at"]).all()

    # Mutate future post p3 massively -> p1 and p2 features MUST remain identical
    posts_mutated = posts.copy()
    posts_mutated.loc[2, "views_count"] = 1
    posts_mutated.loc[2, "likes_count"] = 0
    f_mut = build_youniverse_features(posts_mutated, ts)

    pd.testing.assert_frame_equal(
        f_orig.loc[:1, CAUSAL_FEATURE_COLUMNS],
        f_mut.loc[:1, CAUSAL_FEATURE_COLUMNS],
    )


def test_youtube_in_omits_subscriber_leakage() -> None:
    posts = _sample_posts()
    feat = build_youtube_in_features(posts)
    assert feat["subs_at_publish"].isna().all()
    assert feat["delta_subs_4w"].isna().all()
    assert np.isclose(feat.loc[1, "rolling_views_med_5"], 1000.0)
    assert np.isclose(feat.loc[2, "rolling_views_med_5"], 3000.0)  # median of [1000, 5000]
