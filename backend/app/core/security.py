"""Optional workspace key and an in-process sliding-window rate limiter."""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import Depends, Header, Request

from app.core.config import Settings, get_settings
from app.core.errors import AppError

SettingsDep = Annotated[Settings, Depends(get_settings)]


async def require_workspace_key(
    settings: SettingsDep, x_demo_workspace_key: Annotated[str | None, Header()] = None
) -> None:
    if settings.demo_workspace_key is None:
        return
    expected = settings.demo_workspace_key.get_secret_value().encode()
    if not hmac.compare_digest((x_demo_workspace_key or "").encode(), expected):
        raise AppError(401, "WORKSPACE_KEY_REQUIRED", "A valid X-Demo-Workspace-Key is required.")


class SlidingWindowLimiter:
    """Per-instance limiter; global quota is bounded by Cloud Run --max-instances."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str, limit: int, window: float = 60.0) -> None:
        now = time.monotonic()
        if len(self._hits) > 10_000:  # Bound memory against address-rotating clients.
            self._hits = defaultdict(
                deque, {k: v for k, v in self._hits.items() if v and v[-1] > now - window}
            )
        hits = self._hits[key]
        while hits and hits[0] <= now - window:
            hits.popleft()
        if len(hits) >= limit:
            raise AppError(
                429,
                "RATE_LIMITED",
                "Too many planning requests. Please retry in a minute.",
                retry_after_seconds=max(1, round(window - (now - hits[0]))),
            )
        hits.append(now)

    def reset(self) -> None:
        self._hits.clear()


limiter = SlidingWindowLimiter()


async def llm_rate_limit(request: Request, settings: SettingsDep) -> None:
    client = request.client.host if request.client else "unknown"
    if settings.trust_proxy_headers:
        # The trusted front end appends the real peer last; earlier entries are spoofable.
        forwarded = request.headers.get("x-forwarded-for", "")
        client = forwarded.split(",")[-1].strip() or client
    limiter.hit(client, settings.rate_limit_llm_per_minute)
