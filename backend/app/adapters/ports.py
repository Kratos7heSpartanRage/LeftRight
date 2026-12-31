"""Typed agent ports. Implementations are interchangeable: mock | local | http."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any, NamedTuple, Protocol


class AgentUnavailableError(Exception):
    """An agent could not produce evidence (missing artifact, crash or timeout)."""


class CategoryMatch(NamedTuple):
    category: str
    score: float  # Mean brand fit of the category's ten best creators.
    fitting: int  # Creators at or above the default brand-fit minimum.


class InfluencerIntelPort(Protocol):
    """Contract A. Returns raw rows; the gateway validates each one."""

    async def predict(
        self, creator_ids: Sequence[str], feature_cutoff_at: datetime | None = None
    ) -> list[dict[str, Any]]: ...


class CampaignAuditorPort(Protocol):
    """Contract B. Returns ``(auditor_version, raw_rows)``."""

    async def assess(
        self, brief_text: str, product_keywords: Sequence[str], creator_ids: Sequence[str]
    ) -> tuple[str, list[dict[str, Any]]]: ...
