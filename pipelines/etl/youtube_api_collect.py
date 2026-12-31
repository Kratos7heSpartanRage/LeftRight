"""Official YouTube Data API v3 collector for public Indian creators.

Collects 200-300 public Indian creators across 12 consumer-brand verticals using
channels.list -> playlistItems.list (UU... uploads) -> batched videos.list (50/call).
Pseudonymizes all channel/video IDs with salted HMAC-SHA256, applies the 21-day
right-censoring maturity filter, and stamps 30-day TTL metadata (Sec III.E.4).
"""

from __future__ import annotations

import argparse
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from dotenv import load_dotenv

from pipelines.etl.pseudonymize import (
    compute_ttl_timestamps,
    get_pseudonym_salt,
    hash_external_id,
    make_pseudonym_id,
    tier_from_followers,
)

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

# Curated Indian search queries across the 12 project verticals (used only if --discover is enabled
# or seed file has fewer than --target-creators channels).
VERTICAL_DISCOVERY_QUERIES: dict[str, list[str]] = {
    "beauty_skincare": [
        "indian skincare routine sunscreen review",
        "indian beauty makeup tutorial hindi",
        "dermatologist skincare india",
    ],
    "campus_lifestyle": [
        "indian college vlog hostel life",
        "delhi university mumbai college day in my life",
    ],
    "fitness_wellness": [
        "indian fitness workout nutrition hindi",
        "home workout india protein diet",
    ],
    "mens_grooming": [
        "mens grooming skincare india beard",
        "indian mens fashion hair styling",
    ],
    "comedy_entertainment": [
        "indian comedy sketch relatable",
        "desi standup comedy shorts",
    ],
    "tech_gadgets": [
        "indian tech review smartphone unboxing",
        "budget gadgets india hindi tech",
    ],
    "home_interior": [
        "home interior design ideas india",
        "low budget home makeover india",
        "home decor haul hindi",
        "modular kitchen design india price",
        "small house tour middle class india",
    ],
    "food_beverage": [
        "easy recipe hindi",
        "indian street food vlog",
        "snacks review india hindi",
        "coffee tea review india",
        "restaurant review india",
    ],
    "fashion_apparel": [
        "kurti haul india",
        "outfit ideas indian women",
        "sneakers review india",
        "mens fashion haul india budget",
        "saree styling hindi",
    ],
    "travel_tourism": [
        "india travel vlog budget trip",
        "family trip vlog hindi",
        "hotel review india",
        "solo travel india itinerary",
        "hill station trip hindi",
    ],
    "personal_finance": [
        "mutual fund for beginners hindi",
        "personal finance india salary",
        "credit card review india",
        "term insurance explained hindi",
        "how to save money middle class india",
    ],
    "parenting_family": [
        "indian mom vlog baby care",
        "parenting tips hindi",
        "baby products review india",
        "kids activities at home india",
        "pregnancy tips hindi",
    ],
}

# Searched only with --recent-uploads, on top of the queries above, to deepen thin niches.
EXTRA_VIDEO_QUERIES: dict[str, list[str]] = {
    "beauty_skincare": ["best sunscreen india review hindi", "face serum moisturiser review india"],
    "campus_lifestyle": ["college student hostel essentials india", "study routine student vlog hindi"],
    "fitness_wellness": [
        "running shoes review india",
        "whey protein review india hindi",
        "yoga for beginners hindi",
    ],
    "mens_grooming": [
        "best trimmer for men india review",
        "beard growth oil men hindi",
        "mens face wash skincare routine hindi",
    ],
    "comedy_entertainment": ["comedy web series hindi new episode", "stand up comedy hindi"],
    "tech_gadgets": [
        "best earbuds under 2000 india review",
        "smartwatch review india hindi",
        "best laptop for students india",
        "power bank bluetooth speaker review hindi",
    ],
}

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


def parse_iso8601_duration(duration: str | None) -> int:
    """Parse YouTube ISO-8601 duration (e.g., 'PT1M15S') into total seconds."""
    if not duration:
        return 0
    match = _ISO_DURATION_RE.match(duration.strip())
    if not match:
        return 0
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def classify_content_format(duration_sec: int) -> str:
    """Separate Shorts (<= 60s) from Long-form (> 60s) per March 2025 Shorts view rule."""
    return "short" if duration_sec <= 60 else "long_form"


class QuotaBudgetError(RuntimeError):
    """The next call would exceed the caller's quota budget."""


class YouTubeCollector:
    """Quota-aware YouTube Data API v3 client."""

    def __init__(
        self,
        api_key: str,
        timeout: float = 20.0,
        max_quota_units: int | None = None,
        verticals: list[str] | None = None,
    ) -> None:
        self.api_key = api_key
        self.quota_units_used = 0
        self.max_quota_units = max_quota_units
        self._quota_lock = threading.Lock()
        self.queries = {
            v: q for v, q in VERTICAL_DISCOVERY_QUERIES.items() if not verticals or v in verticals
        }
        self.client = httpx.Client(base_url=YOUTUBE_API_BASE, timeout=timeout)

    def close(self) -> None:
        self.client.close()

    def _get(self, endpoint: str, params: dict[str, Any], unit_cost: int) -> dict[str, Any]:
        with self._quota_lock:
            if (
                self.max_quota_units is not None
                and self.quota_units_used + unit_cost > self.max_quota_units
            ):
                raise QuotaBudgetError(f"quota budget of {self.max_quota_units} units reached")
            self.quota_units_used += unit_cost
        merged = {**params, "key": self.api_key}
        resp = self.client.get(endpoint, params=merged)
        resp.raise_for_status()
        return resp.json()

    def discover_channels(self, per_query: int = 20) -> list[tuple[str, str]]:
        """Discover public Indian channels via search.list (100 units/query)."""
        discovered: dict[str, str] = {}
        for vertical, queries in self.queries.items():
            for query in queries:
                data = self._get(
                    "/search",
                    {
                        "part": "snippet",
                        "q": query,
                        "type": "channel",
                        "regionCode": "IN",
                        "relevanceLanguage": "en",
                        "maxResults": min(per_query, 50),
                    },
                    unit_cost=100,
                )
                for item in data.get("items", []):
                    cid = item.get("snippet", {}).get("channelId") or item.get("id", {}).get("channelId")
                    if cid and cid not in discovered:
                        discovered[cid] = vertical
        return list(discovered.items())

    def discover_recent_uploaders(
        self, min_age_days: int, max_age_days: int = 90
    ) -> list[tuple[str, str]]:
        """Discover channels through their recent videos (100 units/query).

        The window matches the maturity filter, so every channel found has a usable recent post.
        Verticals take turns, so --target-creators does not starve the later ones.
        """
        now = datetime.now(UTC)
        window = {
            "publishedAfter": (now - timedelta(days=max_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "publishedBefore": (now - timedelta(days=min_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        by_vertical: dict[str, list[str]] = {}
        for vertical, queries in self.queries.items():
            found = by_vertical.setdefault(vertical, [])
            for query in [*queries, *EXTRA_VIDEO_QUERIES.get(vertical, [])]:
                data = self._get(
                    "/search",
                    {
                        "part": "snippet",
                        "q": query,
                        "type": "video",
                        "regionCode": "IN",
                        "maxResults": 50,
                        **window,
                    },
                    unit_cost=100,
                )
                found.extend(i["snippet"]["channelId"] for i in data.get("items", []))
        discovered: dict[str, str] = {}
        for rank in range(max(map(len, by_vertical.values()))):
            for vertical, found in by_vertical.items():
                if rank < len(found):
                    discovered.setdefault(found[rank], vertical)
        return list(discovered.items())

    def fetch_channels_metadata(
        self,
        channel_vertical_pairs: list[tuple[str, str]],
    ) -> list[dict[str, Any]]:
        """Batch channels.list (50 IDs/call = 1 unit/batch)."""
        vertical_map = dict(channel_vertical_pairs)
        channel_ids = list(vertical_map.keys())
        results: list[dict[str, Any]] = []

        for i in range(0, len(channel_ids), 50):
            batch = channel_ids[i : i + 50]
            data = self._get(
                "/channels",
                {
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(batch),
                    "maxResults": 50,
                },
                unit_cost=1,
            )
            for item in data.get("items", []):
                cid = item["id"]
                stats = item.get("statistics", {})
                snippet = item.get("snippet", {})
                uploads_id = (
                    item.get("contentDetails", {})
                    .get("relatedPlaylists", {})
                    .get("uploads")
                )
                if not uploads_id:
                    continue
                results.append(
                    {
                        "raw_channel_id": cid,
                        "primary_topic_slug": vertical_map.get(cid, "general"),
                        "country_code": snippet.get("country") or "IN",
                        "country_stated": bool(snippet.get("country")),
                        "latest_followers": int(stats["subscriberCount"])
                        if "subscriberCount" in stats and not stats.get("hiddenSubscriberCount")
                        else None,
                        "uploads_playlist_id": uploads_id,
                    }
                )
        return results

    def fetch_upload_video_ids(self, uploads_playlist_id: str, max_posts: int = 120) -> list[str]:
        """Fetch recent upload video IDs from UU... playlist (1 unit/page of 50)."""
        video_ids: list[str] = []
        page_token: str | None = None
        while len(video_ids) < max_posts:
            params: dict[str, Any] = {
                "part": "contentDetails",
                "playlistId": uploads_playlist_id,
                "maxResults": min(50, max_posts - len(video_ids)),
            }
            if page_token:
                params["pageToken"] = page_token
            try:
                data = self._get("/playlistItems", params, unit_cost=1)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    break
                raise
            for item in data.get("items", []):
                vid = item.get("contentDetails", {}).get("videoId")
                if vid:
                    video_ids.append(vid)
            page_token = data.get("nextPageToken")
            if not page_token:
                break
        return video_ids

    def fetch_videos_details(self, video_ids: list[str]) -> list[dict[str, Any]]:
        """Batch videos.list (50 IDs/call = 1 unit/batch)."""
        videos: list[dict[str, Any]] = []
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i : i + 50]
            data = self._get(
                "/videos",
                {
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(batch),
                    "maxResults": 50,
                },
                unit_cost=1,
            )
            videos.extend(data.get("items", []))
        return videos


def load_seed_csv(seed_path: Path) -> list[tuple[str, str]]:
    """Load (channel_id, primary_topic_slug) pairs from a CSV file."""
    df = pd.read_csv(seed_path)
    if "channel_id" not in df.columns:
        raise ValueError(f"Seed CSV {seed_path} must contain a 'channel_id' column")
    topic_col = "primary_topic_slug" if "primary_topic_slug" in df.columns else None
    pairs: list[tuple[str, str]] = []
    for _, row in df.iterrows():
        cid = str(row["channel_id"]).strip()
        topic = str(row[topic_col]).strip() if topic_col and pd.notna(row[topic_col]) else "general"
        if cid:
            pairs.append((cid, topic))
    return pairs


def collect_and_pseudonymize(
    api_key: str,
    salt: str,
    seed_pairs: list[tuple[str, str]],
    discover: bool,
    target_creators: int,
    max_posts_per_creator: int,
    min_age_days: int,
    out_dir: Path,
    recent_uploads: bool = False,
    max_quota_units: int | None = None,
    verticals: list[str] | None = None,
    append: bool = False,
) -> tuple[Path, Path, int]:
    """Run collection, pseudonymization, maturity filtering, and Parquet export.

    With ``append``, creators already in ``out_dir`` keep their rows, ids and expiry dates, and
    ``target_creators`` counts only new ones.
    """
    creators_path = out_dir / "youtube_in_creators.parquet"
    posts_path = out_dir / "youtube_in_posts.parquet"
    old_creators = pd.read_parquet(creators_path) if append else pd.DataFrame()
    old_posts = pd.read_parquet(posts_path) if append else pd.DataFrame()
    known = set(old_creators["external_id_hash"]) if append else set()
    first_index = 1 + (
        int(old_creators["creator_id"].str.extract(r"(\d+)$")[0].astype(int).max()) if append else 0
    )
    fetched_at, expires_at = compute_ttl_timestamps(ttl_days=30)
    maturity_cutoff = fetched_at - timedelta(days=min_age_days)

    collector = YouTubeCollector(
        api_key=api_key, max_quota_units=max_quota_units, verticals=verticals
    )
    try:
        pairs_dict = dict(seed_pairs)
        if discover and len(pairs_dict) < target_creators:
            found = (
                collector.discover_recent_uploaders(min_age_days)
                if recent_uploads
                else collector.discover_channels(per_query=25)
            )
            for cid, topic in found:
                if cid not in pairs_dict and hash_external_id(cid, salt) not in known:
                    pairs_dict[cid] = topic
                if len(pairs_dict) >= target_creators:
                    break

        selected_pairs = list(pairs_dict.items())[:target_creators]
        channels = collector.fetch_channels_metadata(selected_pairs)

        if recent_uploads:  # Do not spend quota on channels that state another country.
            channels = [ch for ch in channels if ch["country_code"] == "IN"]
            stated = sum(ch["country_stated"] for ch in channels)
            print(f"{len(channels)} channels kept; {stated} state India, the rest state no country")

        stop = threading.Event()

        def fetch_videos(ch: dict[str, Any]) -> list[dict[str, Any]]:
            """Videos of one channel; empty once quota runs out, so finished work is kept."""
            if stop.is_set():
                return []
            try:
                ids = collector.fetch_upload_video_ids(
                    ch["uploads_playlist_id"], max_posts=max_posts_per_creator
                )
                return collector.fetch_videos_details(ids)
            except QuotaBudgetError:
                stop.set()
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in (403, 429):
                    raise
                stop.set()
            return []

        with ThreadPoolExecutor(max_workers=6) as pool:
            all_videos = list(pool.map(fetch_videos, channels))
        if stop.is_set():
            print("Quota ran out: channels not yet fetched have no posts.")

        creator_rows: list[dict[str, Any]] = []
        post_rows: list[dict[str, Any]] = []

        for idx, (ch, videos) in enumerate(
            zip(channels, all_videos, strict=True), start=first_index
        ):
            creator_id = make_pseudonym_id("cr_in", idx, width=3)
            ext_hash = hash_external_id(ch["raw_channel_id"], salt)
            topic_slug = ch["primary_topic_slug"]
            tier = tier_from_followers(ch["latest_followers"])

            creator_rows.append(
                {
                    "creator_id": creator_id,
                    "platform": "youtube",
                    "external_id_hash": ext_hash,
                    "display_alias": f"IN {topic_slug.replace('_', ' ').title()} #{idx:03d}",
                    "primary_topic_slug": topic_slug,
                    "tier": tier,
                    "latest_followers": ch["latest_followers"],
                    "country_code": ch["country_code"],
                    "fetched_at": fetched_at.isoformat(),
                    "expires_at": expires_at.isoformat(),
                }
            )

            for v in videos:
                snippet = v.get("snippet", {})
                stats = v.get("statistics", {})
                content = v.get("contentDetails", {})

                pub_raw = snippet.get("publishedAt")
                if not pub_raw:
                    continue
                published_at = datetime.fromisoformat(pub_raw.replace("Z", "+00:00")).astimezone(UTC)
                if published_at > maturity_cutoff:
                    # Drop posts younger than min_age_days (right-censoring protection)
                    continue

                duration_sec = parse_iso8601_duration(content.get("duration"))
                post_rows.append(
                    {
                        "post_id": f"yt_{hash_external_id(v['id'], salt)[:16]}",
                        "creator_id": creator_id,
                        "published_at": published_at.isoformat(),
                        "content_format": classify_content_format(duration_sec),
                        "duration_sec": duration_sec,
                        "topic_slug": topic_slug,
                        "title": snippet.get("title", ""),
                        "views_count": int(stats.get("viewCount", 0)),
                        "likes_count": int(stats.get("likeCount", 0)),
                        "comments_count": int(stats.get("commentCount", 0)),
                        # Explicit NULL on YT API so temporal splits never leak current subscribers
                        "followers_at_publish": None,
                        "ingested_at": fetched_at.isoformat(),
                        "expires_at": expires_at.isoformat(),
                    }
                )
        quota_used = collector.quota_units_used
    finally:
        collector.close()

    out_dir.mkdir(parents=True, exist_ok=True)
    creators, posts = pd.DataFrame(creator_rows), pd.DataFrame(post_rows)
    if append:
        creators = pd.concat([old_creators, creators], ignore_index=True)
        posts = pd.concat([old_posts, posts], ignore_index=True).drop_duplicates("post_id")
    creators.to_parquet(creators_path, index=False)
    posts.to_parquet(posts_path, index=False)
    return creators_path, posts_path, quota_used


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Collect pseudonymized Indian YouTube corpus.")
    parser.add_argument("--seed-file", type=Path, default=None, help="Optional CSV with channel_id,primary_topic_slug")
    parser.add_argument("--discover", action="store_true", help="Use search.list discovery across 12 Indian verticals")
    parser.add_argument(
        "--recent-uploads",
        action="store_true",
        help="With --discover: find channels through recent videos and skip stated non-Indian ones",
    )
    parser.add_argument("--max-quota", type=int, default=None, help="Stop before using more units")
    parser.add_argument(
        "--verticals",
        nargs="+",
        choices=sorted(VERTICAL_DISCOVERY_QUERIES),
        help="With --discover: search only these verticals",
    )
    parser.add_argument(
        "--append", action="store_true", help="Add to the corpus in --out-dir instead of replacing it"
    )
    parser.add_argument("--target-creators", type=int, default=250)
    parser.add_argument("--max-posts-per-creator", type=int, default=120)
    parser.add_argument("--min-age-days", type=int, default=21)
    parser.add_argument("--out-dir", type=Path, default=Path("data/processed"))
    args = parser.parse_args()

    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key or api_key == "your_youtube_data_api_v3_key_here":
        raise RuntimeError("Set YOUTUBE_API_KEY in .env before running youtube_api_collect.py")

    salt = get_pseudonym_salt()
    seed_pairs = load_seed_csv(args.seed_file) if args.seed_file and args.seed_file.exists() else []
    if not seed_pairs and not args.discover:
        raise ValueError("Provide --seed-file or pass --discover to discover Indian creators.")

    creators_path, posts_path, quota_used = collect_and_pseudonymize(
        api_key=api_key,
        salt=salt,
        seed_pairs=seed_pairs,
        discover=args.discover,
        target_creators=args.target_creators,
        max_posts_per_creator=args.max_posts_per_creator,
        min_age_days=args.min_age_days,
        out_dir=args.out_dir,
        recent_uploads=args.recent_uploads,
        max_quota_units=args.max_quota,
        verticals=args.verticals,
        append=args.append,
    )
    print(f"Saved creators -> {creators_path}")
    print(f"Saved posts    -> {posts_path}")
    print(f"YouTube API quota units consumed: {quota_used}")


if __name__ == "__main__":
    main()
