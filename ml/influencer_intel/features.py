"""Strictly causal lag-feature engineering for Influencer Intel.

Enforces zero look-ahead leakage:
1. YouNiverse timeseries join uses pd.merge_asof(..., allow_exact_matches=False)
   so only weekly snapshots strictly preceding `published_at` are visible.
2. Post-level rolling statistics use `.shift(1)` per creator ordered by
   `published_at`, ensuring a post never sees its own or future outcomes.
3. Live YouTube API v3 features explicitly omit `latest_followers` /
   `subscriberCount` from temporal evaluation features.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

CAUSAL_FEATURE_COLUMNS = [
    "prior_posts_count",
    "rolling_views_med_5",
    "rolling_views_iqr_5",
    "rolling_views_med_20",
    "rolling_views_iqr_20",
    "rolling_eng_med_5",
    "rolling_eng_med_20",
    "rolling_er_med_5",
    "days_since_prev_post",
    "format_is_short",
    "duration_sec",
    "publish_hour_utc",
    "publish_dow_utc",
    "title_len",
    "subs_at_publish",
    "delta_subs_4w",
    "ts_activity",
]


def _rolling_iqr(series: pd.Series, window: int) -> pd.Series:
    q75 = series.rolling(window, min_periods=1).quantile(0.75)
    q25 = series.rolling(window, min_periods=1).quantile(0.25)
    return q75 - q25


def compute_causal_post_lags(posts_df: pd.DataFrame, has_comments: bool = True) -> pd.DataFrame:
    """Compute strictly causal pre-post rolling features per creator."""
    if posts_df.empty:
        return posts_df.copy()

    df = posts_df.copy()
    df["published_at"] = pd.to_datetime(df["published_at"], utc=True)
    df = df.sort_values(["creator_id", "published_at", "post_id"]).reset_index(drop=True)

    views = pd.to_numeric(df["views_count"], errors="coerce").fillna(0.0).clip(lower=0.0)
    likes = pd.to_numeric(df["likes_count"], errors="coerce").fillna(0.0).clip(lower=0.0)
    comments = (
        pd.to_numeric(df["comments_count"], errors="coerce").fillna(0.0).clip(lower=0.0)
        if has_comments and "comments_count" in df.columns
        else pd.Series(0.0, index=df.index)
    )
    eng = likes + comments

    df["views_count_clean"] = views
    df["eng_count_clean"] = eng
    df["log1p_views"] = np.log1p(views)
    df["log1p_eng"] = np.log1p(eng)
    df["_er_raw"] = eng / np.maximum(views, 1.0)

    # Shift by 1 within each creator so post t only sees posts < t
    g = df.groupby("creator_id", sort=False)
    df["prior_posts_count"] = g.cumcount()

    shifted_views = g["views_count_clean"].shift(1)
    shifted_eng = g["eng_count_clean"].shift(1)
    shifted_er = g["_er_raw"].shift(1)

    df["rolling_views_med_5"] = (
        shifted_views.groupby(df["creator_id"]).rolling(5, min_periods=1).median().reset_index(level=0, drop=True)
    )
    df["rolling_views_iqr_5"] = (
        shifted_views.groupby(df["creator_id"]).apply(lambda s: _rolling_iqr(s, 5)).reset_index(level=0, drop=True)
    )
    df["rolling_views_med_20"] = (
        shifted_views.groupby(df["creator_id"]).rolling(20, min_periods=1).median().reset_index(level=0, drop=True)
    )
    df["rolling_views_iqr_20"] = (
        shifted_views.groupby(df["creator_id"]).apply(lambda s: _rolling_iqr(s, 20)).reset_index(level=0, drop=True)
    )
    df["rolling_eng_med_5"] = (
        shifted_eng.groupby(df["creator_id"]).rolling(5, min_periods=1).median().reset_index(level=0, drop=True)
    )
    df["rolling_eng_med_20"] = (
        shifted_eng.groupby(df["creator_id"]).rolling(20, min_periods=1).median().reset_index(level=0, drop=True)
    )
    df["rolling_er_med_5"] = (
        shifted_er.groupby(df["creator_id"]).rolling(5, min_periods=1).median().reset_index(level=0, drop=True)
    )

    prev_pub = g["published_at"].shift(1)
    df["days_since_prev_post"] = (df["published_at"] - prev_pub).dt.total_seconds() / 86400.0

    df["format_is_short"] = (df["content_format"] == "short").astype(int)
    df["duration_sec"] = pd.to_numeric(df["duration_sec"], errors="coerce").fillna(0).astype(int)
    df["publish_hour_utc"] = df["published_at"].dt.hour.astype(int)
    df["publish_dow_utc"] = df["published_at"].dt.dayofweek.astype(int)
    df["title_len"] = df["title"].fillna("").astype(str).str.len().astype(int)

    return df.drop(columns=["_er_raw"])


def join_youniverse_timeseries_causal(
    posts_df: pd.DataFrame,
    timeseries_df: pd.DataFrame,
) -> pd.DataFrame:
    """Join weekly YouNiverse timeseries strictly where week_start < published_at."""
    df = posts_df.copy()
    if timeseries_df.empty:
        df["matched_week_start"] = pd.NaT
        df["subs_at_publish"] = np.nan
        df["delta_subs_4w"] = np.nan
        df["ts_activity"] = np.nan
        return df

    ts = timeseries_df.copy()
    ts["week_start"] = pd.to_datetime(ts["week_start"], utc=True)
    ts = ts.sort_values(["creator_id", "week_start"]).reset_index(drop=True)
    ts["delta_subs_4w"] = (
        ts.groupby("creator_id")["delta_subs"]
        .rolling(4, min_periods=1)
        .sum()
        .reset_index(level=0, drop=True)
    )
    ts_renamed = ts[
        ["creator_id", "week_start", "subs", "delta_subs_4w", "activity"]
    ].rename(
        columns={
            "week_start": "matched_week_start",
            "subs": "subs_at_publish",
            "activity": "ts_activity",
        }
    )

    df["published_at"] = pd.to_datetime(df["published_at"], utc=True)
    # merge_asof requires global sort on the `on` key
    df_sorted = df.sort_values("published_at").reset_index(drop=True)
    ts_sorted = ts_renamed.sort_values("matched_week_start").reset_index(drop=True)

    merged = pd.merge_asof(
        df_sorted,
        ts_sorted,
        left_on="published_at",
        right_on="matched_week_start",
        by="creator_id",
        direction="backward",
        allow_exact_matches=False,
    )
    return merged.sort_values(["creator_id", "published_at", "post_id"]).reset_index(drop=True)


def build_youniverse_features(
    posts_df: pd.DataFrame,
    timeseries_df: pd.DataFrame,
) -> pd.DataFrame:
    """Full causal feature pipeline for YouNiverse v1.1."""
    lagged = compute_causal_post_lags(posts_df, has_comments=False)
    return join_youniverse_timeseries_causal(lagged, timeseries_df)


def build_youtube_in_features(posts_df: pd.DataFrame) -> pd.DataFrame:
    """Full causal feature pipeline for live Indian YouTube API v3 (no subscriber leakage)."""
    df = compute_causal_post_lags(posts_df, has_comments=True)
    df["subs_at_publish"] = np.nan
    df["delta_subs_4w"] = np.nan
    df["ts_activity"] = np.nan
    return df
