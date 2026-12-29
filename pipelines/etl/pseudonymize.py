"""Pseudonymization, tiering, and 30-day TTL helpers for Spend It Right ETL."""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta

from dotenv import load_dotenv

_PLACEHOLDER_SALT = "replace_with_32_byte_random_hex_string"


def get_pseudonym_salt() -> str:
    """Return the HMAC-SHA256 salt from environment or .env, failing if missing."""
    load_dotenv()
    salt = os.getenv("PSEUDONYM_SALT", "").strip()
    if not salt or salt == _PLACEHOLDER_SALT:
        raise RuntimeError(
            "PSEUDONYM_SALT is missing or still set to the placeholder value. "
            "Set a 32-byte random hex string in .env before running ETL."
        )
    return salt


def hash_external_id(raw_id: str, salt: str) -> str:
    """Compute a deterministic salted HMAC-SHA256 hex digest for a platform ID."""
    if not raw_id:
        raise ValueError("raw_id must be non-empty")
    return hmac.new(salt.encode("utf-8"), raw_id.encode("utf-8"), hashlib.sha256).hexdigest()


def make_pseudonym_id(prefix: str, index: int, width: int = 4) -> str:
    """Format a deterministic pseudonymous creator ID (e.g., cr_in_0001)."""
    if index < 1:
        raise ValueError("index must be >= 1")
    return f"{prefix}_{index:0{width}d}"


def compute_ttl_timestamps(
    fetched_at: datetime | None = None,
    ttl_days: int = 30,
) -> tuple[datetime, datetime]:
    """Return UTC (fetched_at, expires_at) timestamps for YouTube API Sec III.E.4 TTL."""
    now = fetched_at.astimezone(UTC) if fetched_at else datetime.now(UTC)
    return now, now + timedelta(days=ttl_days)


def tier_from_followers(followers: int | None) -> str:
    """Map subscriber/follower count to canonical creator tier."""
    if followers is None or followers < 0:
        return "unknown"
    if followers < 10_000:
        return "nano"
    if followers < 100_000:
        return "micro"
    if followers < 500_000:
        return "mid_tier"
    if followers < 2_000_000:
        return "macro"
    return "mega"
