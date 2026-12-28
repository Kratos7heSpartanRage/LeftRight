"""Stream-filtered YouNiverse v1.1 Parquet extractor (CC BY 4.0).

Downloads and filters `df_channels_en`, `df_timeseries_en`, and `yt_metadata_en`
from the `matcav/youniverse` Hugging Face mirror into pseudonymized Parquet files
in `data/processed/` (~800-1,500 active creators, 150K-250K posts).
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq
from huggingface_hub import HfApi, hf_hub_download

from pipelines.etl.pseudonymize import (
    get_pseudonym_salt,
    hash_external_id,
    make_pseudonym_id,
    tier_from_followers,
)

HF_REPO_ID = "matcav/youniverse"

DEFAULT_CATEGORIES = (
    "Howto & Style",
    "Science & Technology",
    "Comedy",
    "Entertainment",
    "Sports",
    "People & Blogs",
    "Education",
)


def select_active_channels(
    channels_df: pd.DataFrame,
    target_creators: int = 1200,
    min_subscribers: int = 5_000,
    min_videos: int = 20,
    categories: tuple[str, ...] = DEFAULT_CATEGORIES,
    seed: int = 42,
) -> pd.DataFrame:
    """Filter active channels and sample stratified across tiers."""
    df = channels_df.copy()
    df["subscribers_num"] = pd.to_numeric(df["subscribers_cc"], errors="coerce")
    df["videos_num"] = pd.to_numeric(df["videos_cc"], errors="coerce")

    mask = (
        df["category_cc"].isin(categories)
        & (df["subscribers_num"] >= min_subscribers)
        & (df["videos_num"] >= min_videos)
    )
    filtered = df.loc[mask, ["channel", "category_cc", "subscribers_num", "videos_num"]].dropna()
    if len(filtered) <= target_creators:
        return filtered.reset_index(drop=True)

    filtered["tier"] = filtered["subscribers_num"].astype(int).map(tier_from_followers)
    per_tier = max(1, target_creators // filtered["tier"].nunique())
    sampled = (
        filtered.groupby("tier", group_keys=False)
        .apply(lambda g: g.sample(n=min(len(g), per_tier), random_state=seed))
        .reset_index(drop=True)
    )
    if len(sampled) < target_creators:
        remaining = filtered[~filtered["channel"].isin(sampled["channel"])]
        extra = remaining.sample(
            n=min(len(remaining), target_creators - len(sampled)),
            random_state=seed,
        )
        sampled = pd.concat([sampled, extra], ignore_index=True)
    return sampled.iloc[:target_creators].reset_index(drop=True)


def pseudonymize_channels(selected_df: pd.DataFrame, salt: str) -> tuple[pd.DataFrame, dict[str, str]]:
    """Assign cr_yn_XXXX IDs and salted HMAC-SHA256 hashes; strip raw handles/names."""
    raw_to_pseudo: dict[str, str] = {}
    rows: list[dict[str, Any]] = []
    for idx, row in enumerate(selected_df.itertuples(index=False), start=1):
        raw_id = str(row.channel)
        creator_id = make_pseudonym_id("cr_yn", idx, width=4)
        raw_to_pseudo[raw_id] = creator_id
        subs = int(row.subscribers_num)
        rows.append(
            {
                "creator_id": creator_id,
                "platform": "youtube",
                "external_id_hash": hash_external_id(raw_id, salt),
                "display_alias": f"YN {str(row.category_cc)} #{idx:04d}",
                "primary_topic_slug": str(row.category_cc).lower().replace(" & ", "_").replace(" ", "_"),
                "tier": tier_from_followers(subs),
                "latest_followers": subs,
                "country_code": "EN",
            }
        )
    return pd.DataFrame(rows), raw_to_pseudo


def filter_timeseries_df(
    ts_df: pd.DataFrame,
    raw_to_pseudo: dict[str, str],
) -> pd.DataFrame:
    """Filter weekly timeseries to selected creators and cast numeric columns."""
    sub = ts_df[ts_df["channel"].isin(raw_to_pseudo)].copy()
    if sub.empty:
        return sub
    sub["creator_id"] = sub["channel"].map(raw_to_pseudo)
    sub["week_start"] = pd.to_datetime(sub["datetime"], utc=True, errors="coerce")
    for col in ("views", "delta_views", "subs", "delta_subs", "videos", "delta_videos", "activity"):
        sub[col] = pd.to_numeric(sub[col], errors="coerce")
    keep_cols = [
        "creator_id",
        "week_start",
        "views",
        "delta_views",
        "subs",
        "delta_subs",
        "videos",
        "delta_videos",
        "activity",
    ]
    return sub[keep_cols].dropna(subset=["creator_id", "week_start"]).reset_index(drop=True)


def filter_metadata_df(
    meta_df: pd.DataFrame,
    raw_to_pseudo: dict[str, str],
    salt: str,
    min_age_days: int = 21,
) -> pd.DataFrame:
    """Filter video metadata to selected creators, enforce 21-day maturity, and pseudonymize."""
    sub = meta_df[meta_df["channel_id"].isin(raw_to_pseudo)].copy()
    if sub.empty:
        return sub

    sub["published_at"] = pd.to_datetime(sub["upload_date"], utc=True, errors="coerce")
    sub["crawl_dt"] = pd.to_datetime(sub["crawl_date"], utc=True, errors="coerce")
    sub = sub.dropna(subset=["published_at", "crawl_dt"])

    # Right-censoring protection: drop videos < min_age_days old at crawl_date
    age_days = (sub["crawl_dt"] - sub["published_at"]).dt.total_seconds() / 86400.0
    sub = sub[age_days >= min_age_days].copy()
    if sub.empty:
        return sub

    sub["creator_id"] = sub["channel_id"].map(raw_to_pseudo)
    sub["post_id"] = sub["display_id"].astype(str).map(lambda d: f"yn_{hash_external_id(d, salt)[:16]}")
    sub["duration_sec"] = pd.to_numeric(sub["duration"], errors="coerce").fillna(0).astype(int)
    sub["content_format"] = sub["duration_sec"].map(lambda d: "short" if d <= 60 else "long_form")
    sub["views_count"] = pd.to_numeric(sub["view_count"], errors="coerce").fillna(0).astype("int64")
    sub["likes_count"] = pd.to_numeric(sub["like_count"], errors="coerce").fillna(0).astype("int64")
    sub["topic_slug"] = (
        sub["categories"].fillna("general").astype(str).str.lower().str.replace(" & ", "_", regex=False).str.replace(" ", "_", regex=False)
    )

    keep_cols = [
        "post_id",
        "creator_id",
        "published_at",
        "crawl_dt",
        "content_format",
        "duration_sec",
        "topic_slug",
        "title",
        "tags",
        "views_count",
        "likes_count",
    ]
    return sub[keep_cols].reset_index(drop=True)


def run_youniverse_etl(
    target_creators: int,
    max_posts: int,
    max_meta_shards: int,
    min_age_days: int,
    out_dir: Path,
    salt: str,
) -> tuple[Path, Path, Path]:
    """Download and stream-filter YouNiverse v1.1 from Hugging Face."""
    api = HfApi()
    repo_files = api.list_repo_files(HF_REPO_ID, repo_type="dataset")

    channels_file = hf_hub_download(
        HF_REPO_ID, "df_channels_en/data-00000-of-00001.parquet", repo_type="dataset"
    )
    channels_raw = pd.read_parquet(channels_file)
    selected = select_active_channels(channels_raw, target_creators=target_creators)
    creators_df, raw_to_pseudo = pseudonymize_channels(selected, salt=salt)
    selected_raw_ids = set(raw_to_pseudo.keys())

    # Stream timeseries shards
    ts_shards = sorted(f for f in repo_files if f.startswith("df_timeseries_en/"))
    ts_parts: list[pd.DataFrame] = []
    for shard in ts_shards:
        local = hf_hub_download(HF_REPO_ID, shard, repo_type="dataset")
        df_shard = pd.read_parquet(local)
        filtered_ts = filter_timeseries_df(df_shard, raw_to_pseudo)
        if not filtered_ts.empty:
            ts_parts.append(filtered_ts)
    timeseries_df = pd.concat(ts_parts, ignore_index=True) if ts_parts else pd.DataFrame()

    # Stream yt_metadata_en shards until max_posts or max_meta_shards reached
    meta_shards = sorted(f for f in repo_files if f.startswith("yt_metadata_en/"))[:max_meta_shards]
    post_parts: list[pd.DataFrame] = []
    total_posts = 0
    for shard in meta_shards:
        local = hf_hub_download(HF_REPO_ID, shard, repo_type="dataset")
        pf = pq.ParquetFile(local)
        for batch in pf.iter_batches(
            batch_size=50_000,
            columns=[
                "categories",
                "channel_id",
                "crawl_date",
                "display_id",
                "duration",
                "like_count",
                "tags",
                "title",
                "upload_date",
                "view_count",
            ],
        ):
            df_batch = batch.to_pandas()
            if not df_batch["channel_id"].isin(selected_raw_ids).any():
                continue
            filtered_posts = filter_metadata_df(
                df_batch, raw_to_pseudo, salt=salt, min_age_days=min_age_days
            )
            if not filtered_posts.empty:
                post_parts.append(filtered_posts)
                total_posts += len(filtered_posts)
        if total_posts >= max_posts:
            break

    posts_df = pd.concat(post_parts, ignore_index=True) if post_parts else pd.DataFrame()
    if len(posts_df) > max_posts:
        posts_df = posts_df.iloc[:max_posts].reset_index(drop=True)

    out_dir.mkdir(parents=True, exist_ok=True)
    creators_path = out_dir / "youniverse_creators.parquet"
    ts_path = out_dir / "youniverse_timeseries.parquet"
    posts_path = out_dir / "youniverse_posts.parquet"

    creators_df.to_parquet(creators_path, index=False)
    timeseries_df.to_parquet(ts_path, index=False)
    posts_df.to_parquet(posts_path, index=False)
    return creators_path, ts_path, posts_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract pseudonymized YouNiverse v1.1 subset.")
    parser.add_argument("--target-creators", type=int, default=1200)
    parser.add_argument("--max-posts", type=int, default=200_000)
    parser.add_argument("--max-meta-shards", type=int, default=100)
    parser.add_argument("--min-age-days", type=int, default=21)
    parser.add_argument("--out-dir", type=Path, default=Path("data/processed"))
    args = parser.parse_args()

    salt = get_pseudonym_salt()
    creators_path, ts_path, posts_path = run_youniverse_etl(
        target_creators=args.target_creators,
        max_posts=args.max_posts,
        max_meta_shards=args.max_meta_shards,
        min_age_days=args.min_age_days,
        out_dir=args.out_dir,
        salt=salt,
    )
    print(f"Saved YouNiverse creators   -> {creators_path}")
    print(f"Saved YouNiverse timeseries -> {ts_path}")
    print(f"Saved YouNiverse posts      -> {posts_path}")


if __name__ == "__main__":
    main()
