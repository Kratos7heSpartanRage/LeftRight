"""Naive most-followed baseline shared by the API and Validation Check 4."""

from __future__ import annotations

from collections.abc import Iterable


def top_followed(
    creators: Iterable[tuple[str, float, tuple[int, int, int]]], budget_inr: int, max_posts: int = 1
) -> dict[str, int]:
    """Buy down the follower ranking, skipping anything unaffordable. No guardrails."""
    ranked = sorted(creators, key=lambda c: (-c[1], c[0]))
    remaining, posts = budget_inr, {}
    for cid, _, costs in ranked:
        n = 0
        while n < max_posts and costs[n] <= remaining:
            remaining -= costs[n]
            n += 1
        if n:
            posts[cid] = n
    return posts
