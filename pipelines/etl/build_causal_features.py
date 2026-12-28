"""CLI to build strictly causal feature Parquets for YouNiverse and Indian YouTube."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ml.influencer_intel.features import (
    build_youniverse_features,
    build_youtube_in_features,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build causal lag-feature Parquets.")
    parser.add_argument("--data-dir", type=Path, default=Path("data/processed"))
    args = parser.parse_args()

    yn_posts_path = args.data_dir / "youniverse_posts.parquet"
    yn_ts_path = args.data_dir / "youniverse_timeseries.parquet"
    yt_posts_path = args.data_dir / "youtube_in_posts.parquet"

    if yn_posts_path.exists() and yn_ts_path.exists():
        yn_posts = pd.read_parquet(yn_posts_path)
        yn_ts = pd.read_parquet(yn_ts_path)
        yn_feat = build_youniverse_features(yn_posts, yn_ts)
        matched = yn_feat["matched_week_start"].notna()
        if matched.any():
            assert (
                yn_feat.loc[matched, "matched_week_start"] < yn_feat.loc[matched, "published_at"]
            ).all(), "Temporal leakage detected: matched_week_start >= published_at"
        out_yn = args.data_dir / "youniverse_features.parquet"
        yn_feat.to_parquet(out_yn, index=False)
        print(
            f"Saved {out_yn} | rows={len(yn_feat):,} | "
            f"matched_ts={int(matched.sum()):,} ({matched.mean() * 100:.1f}%)"
        )

    if yt_posts_path.exists():
        yt_posts = pd.read_parquet(yt_posts_path)
        yt_feat = build_youtube_in_features(yt_posts)
        assert yt_feat["subs_at_publish"].isna().all(), (
            "Leakage detected: subs_at_publish must be NaN on live YouTube API data"
        )
        out_yt = args.data_dir / "youtube_in_features.parquet"
        yt_feat.to_parquet(out_yt, index=False)
        print(f"Saved {out_yt} | rows={len(yt_feat):,}")


if __name__ == "__main__":
    main()
