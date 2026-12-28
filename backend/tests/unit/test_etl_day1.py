"""Unit tests for Day 1 ETL: pseudonymization, TTL, YouTube helpers, and YouNiverse filters."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pandas as pd

from pipelines.etl.pseudonymize import (
    compute_ttl_timestamps,
    hash_external_id,
    make_pseudonym_id,
    tier_from_followers,
)
from pipelines.etl.youniverse_subset import (
    filter_metadata_df,
    filter_timeseries_df,
    pseudonymize_channels,
    select_active_channels,
)
from pipelines.etl.youtube_api_collect import (
    classify_content_format,
    parse_iso8601_duration,
)


def test_pseudonymize_and_ttl() -> None:
    salt = "a" * 64
    h1 = hash_external_id("UC_raw_channel_123", salt)
    h2 = hash_external_id("UC_raw_channel_123", salt)
    h3 = hash_external_id("UC_raw_channel_456", salt)
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64

    assert make_pseudonym_id("cr_in", 5, width=3) == "cr_in_005"
    assert make_pseudonym_id("cr_yn", 42, width=4) == "cr_yn_0042"

    now = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
    fetched, expires = compute_ttl_timestamps(fetched_at=now, ttl_days=30)
    assert fetched == now
    assert expires - fetched == timedelta(days=30)

    assert tier_from_followers(5_000) == "nano"
    assert tier_from_followers(50_000) == "micro"
    assert tier_from_followers(250_000) == "mid_tier"
    assert tier_from_followers(1_000_000) == "macro"
    assert tier_from_followers(3_000_000) == "mega"
    assert tier_from_followers(None) == "unknown"


def test_youtube_duration_and_format() -> None:
    assert parse_iso8601_duration("PT45S") == 45
    assert parse_iso8601_duration("PT1M") == 60
    assert parse_iso8601_duration("PT1M15S") == 75
    assert parse_iso8601_duration("PT1H2M3S") == 3723
    assert parse_iso8601_duration(None) == 0

    assert classify_content_format(60) == "short"
    assert classify_content_format(61) == "long_form"


def test_youniverse_filtering_and_pseudonymization() -> None:
    channels_raw = pd.DataFrame(
        [
            {"channel": "UC_A", "category_cc": "Howto & Style", "subscribers_cc": "50000", "videos_cc": "40"},
            {"channel": "UC_B", "category_cc": "Comedy", "subscribers_cc": "2000", "videos_cc": "50"},
            {"channel": "UC_C", "category_cc": "Science & Technology", "subscribers_cc": "300000", "videos_cc": "100"},
        ]
    )
    selected = select_active_channels(channels_raw, target_creators=10, min_subscribers=5000, min_videos=20)
    assert set(selected["channel"]) == {"UC_A", "UC_C"}

    salt = "b" * 64
    creators_df, raw_to_pseudo = pseudonymize_channels(selected, salt=salt)
    assert len(creators_df) == 2
    assert "UC_A" not in creators_df.to_string()
    assert "UC_C" not in creators_df.to_string()

    ts_raw = pd.DataFrame(
        [
            {
                "channel": "UC_A",
                "datetime": "2019-06-03",
                "views": "100000",
                "delta_views": "5000",
                "subs": "48000",
                "delta_subs": "500",
                "videos": "38",
                "delta_videos": "1",
                "activity": "1",
            },
            {
                "channel": "UC_IGNORED",
                "datetime": "2019-06-03",
                "views": "100",
                "delta_views": "1",
                "subs": "10",
                "delta_subs": "0",
                "videos": "1",
                "delta_videos": "0",
                "activity": "0",
            },
        ]
    )
    ts_df = filter_timeseries_df(ts_raw, raw_to_pseudo)
    assert len(ts_df) == 1
    assert ts_df.iloc[0]["creator_id"] == raw_to_pseudo["UC_A"]

    meta_raw = pd.DataFrame(
        [
            {
                "categories": "Howto & Style",
                "channel_id": "UC_A",
                "crawl_date": "2019-10-30",
                "display_id": "vid_mature",
                "duration": 180,
                "like_count": 500.0,
                "tags": "skincare,sunscreen",
                "title": "Summer Sunscreen",
                "upload_date": "2019-09-01",
                "view_count": 12000.0,
            },
            {
                "categories": "Howto & Style",
                "channel_id": "UC_A",
                "crawl_date": "2019-10-30",
                "display_id": "vid_immature",
                "duration": 45,
                "like_count": 50.0,
                "tags": "shorts",
                "title": "Too Recent",
                "upload_date": "2019-10-20",  # Only 10 days before crawl_date -> must be dropped
                "view_count": 1000.0,
            },
        ]
    )
    posts_df = filter_metadata_df(meta_raw, raw_to_pseudo, salt=salt, min_age_days=21)
    assert len(posts_df) == 1
    assert posts_df.iloc[0]["content_format"] == "long_form"
    assert "UC_A" not in posts_df.to_string()
    assert "vid_mature" not in posts_df.to_string()
