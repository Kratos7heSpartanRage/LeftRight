"""Load Member 1's pseudonymized ``youtube_in_*.parquet`` corpus into PostgreSQL."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from ml.campaign_auditor.isolation_forest import verify_pseudonymized_columns
from sqlalchemy import delete, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT
from app.models.tables import Creator, HistoricalPost
from app.seed import seed_catalog, sync_engine
from app.services.trend_scout.topics import TOPIC_BY_SLUG, match_topic
from pipelines.etl.trend_store import upsert_weekly

BATCH = 2_000
MIN_POSTS_PER_WEEK = 5
# Measured to the latest collected post; the collector omits posts younger than 21 days.
ACTIVE_WITHIN_DAYS = 90


def topic_velocity(posts: pd.DataFrame) -> dict[str, dict[date, float]]:
    """Weekly mean of each post's views relative to its creator's own median (capped at 5x).

    Upload counts are not used: the collector keeps only the latest posts per creator, so raw
    counts rise towards the present by construction.
    """
    df = posts[["creator_id", "topic", "published_at", "views_count"]].copy()
    median = df.groupby("creator_id")["views_count"].transform("median").clip(lower=1)
    df["ratio"] = (df["views_count"] / median).clip(upper=5)
    day = df["published_at"].dt.tz_convert("UTC").dt.tz_localize(None).dt.normalize()
    df["week"] = day - pd.to_timedelta(day.dt.weekday, unit="D")
    df = df[df["week"] + pd.Timedelta(days=7) <= day.max()]  # Drop the partial last week.
    weekly = df.groupby(["topic", "week"])["ratio"].agg(["mean", "size"]).reset_index()
    weekly = weekly[weekly["size"] >= MIN_POSTS_PER_WEEK]
    out: dict[str, dict[date, float]] = {}
    for row in weekly.itertuples(index=False):
        out.setdefault(str(row.topic), {})[row.week.date()] = 100 * float(row.mean)
    return out


def _upsert(session: Session, table: Any, rows: list[dict[str, Any]], key: str) -> None:
    for i in range(0, len(rows), BATCH):
        stmt = insert(table)
        changes = {c: stmt.excluded[c] for c in rows[0] if c != key}
        session.execute(
            stmt.on_conflict_do_update(index_elements=[key], set_=changes), rows[i : i + BATCH]
        )


def load(session: Session, creators: pd.DataFrame, posts: pd.DataFrame) -> tuple[int, int]:
    verify_pseudonymized_columns(creators, "creators")
    verify_pseudonymized_columns(posts, "posts")
    missing = {"fetched_at", "expires_at"} - set(creators.columns)
    if missing:
        raise SystemExit(f"creators parquet lacks retention columns: {sorted(missing)}")
    creators, posts = creators.copy(), posts.copy()
    creators["fetched_at"] = pd.to_datetime(creators["fetched_at"], utc=True)
    creators["expires_at"] = pd.to_datetime(creators["expires_at"], utc=True)
    creators = creators[creators["expires_at"] > pd.Timestamp.now(tz="UTC")]
    posts["published_at"] = pd.to_datetime(posts["published_at"], utc=True)
    posts = posts[posts["creator_id"].isin(creators["creator_id"])]
    posts = posts.sort_values(["creator_id", "published_at"])
    if creators.empty or posts.empty:
        raise SystemExit("Every creator in this corpus is past its 30-day limit; re-collect it.")

    seed_catalog(session)
    recent = posts.groupby("creator_id").tail(20)
    medians = recent.groupby("creator_id")["views_count"].median()
    titles = recent.groupby("creator_id")["title"].agg(lambda s: " ".join(s.fillna("")))
    last_post = posts.groupby("creator_id")["published_at"].max()
    rows = []
    topics: dict[str, str] = {}
    for c in creators.to_dict(orient="records"):
        cid, vertical = str(c["creator_id"]), str(c["primary_topic_slug"])
        if cid not in medians.index or vertical not in TOPIC_BY_SLUG:
            continue
        topics[cid] = match_topic(vertical, str(titles[cid]))
        followers = c.get("latest_followers")
        country = str(c.get("country_code") or "IN")
        # Dormant or non-Indian channels still inform trends but are never recommended.
        idle = c["fetched_at"] - last_post[cid]
        active = country == "IN" and idle <= pd.Timedelta(days=ACTIVE_WITHIN_DAYS)
        rows.append(
            {
                "creator_id": cid,
                "platform": "youtube",
                "external_id_hash": c["external_id_hash"],
                "display_alias": c["display_alias"],
                "primary_topic_slug": topics[cid],
                "tier": c["tier"],
                "latest_followers": None if pd.isna(followers) else int(followers),
                "median_recent_views": float(medians[cid]),
                "country_code": country,
                "is_simulated": False,
                "is_active": active,
                "fetched_at": c["fetched_at"].to_pydatetime(),
                "expires_at": c["expires_at"].to_pydatetime(),
            }
        )
    # Each collection renumbers creators, so an ID may now mean another channel. Remove those rows
    # and their posts first, or one creator would inherit another's history.
    current = [(r["creator_id"], r["external_id_hash"]) for r in rows]
    session.execute(
        delete(Creator).where(
            ~Creator.is_simulated,
            tuple_(Creator.creator_id, Creator.external_id_hash).not_in(current),
        )
    )
    _upsert(session, Creator, rows, "creator_id")
    posts = posts[posts["creator_id"].isin(topics)]
    posts["topic"] = posts["creator_id"].map(topics)
    post_rows = [
        {
            "post_id": str(p.post_id),
            "creator_id": str(p.creator_id),
            "published_at": p.published_at.to_pydatetime(),
            "content_format": str(p.content_format),
            "topic_slug": str(p.topic),
            "views_count": int(p.views_count),
            "likes_count": int(p.likes_count),
            "comments_count": int(p.comments_count),
        }
        for p in posts.itertuples(index=False)
    ]
    _upsert(session, HistoricalPost, post_rows, "post_id")
    for slug, values in topic_velocity(posts).items():
        upsert_weekly(session, slug, "yt_velocity_index", values)
    return sum(bool(r["is_active"]) for r in rows), len(post_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data" / "processed")
    args = parser.parse_args()
    creators = pd.read_parquet(args.data_dir / "youtube_in_creators.parquet")
    posts = pd.read_parquet(args.data_dir / "youtube_in_posts.parquet")
    with Session(sync_engine()) as session, session.begin():
        n_creators, n_posts = load(session, creators, posts)
    print(f"Loaded {n_creators} active Indian creators and {n_posts} posts.")


if __name__ == "__main__":
    main()
