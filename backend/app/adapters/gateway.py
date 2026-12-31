"""Adapter selection plus the validation firewall in front of the solver."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from collections.abc import Sequence
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
import structlog
from pydantic import ValidationError

from app.adapters.mocks import MockAuditorAdapter, MockIntelAdapter
from app.adapters.ports import (
    AgentUnavailableError,
    CampaignAuditorPort,
    CategoryMatch,
    InfluencerIntelPort,
)
from app.core.config import Settings, get_settings
from app.schemas.auditor import AuditResponse, CreatorAudit
from app.schemas.intel import CreatorPrediction, IntelPredictResponse

log = structlog.get_logger()


FORECAST_TTL_S = 900
RANK_TIMEOUT_S = 3.0


class LocalIntelPort:
    """Async wrapper over Member 1's synchronous adapter.

    Forecasts do not depend on the brief, so "as of now" results are reused for 15 minutes.
    """

    def __init__(self, artifact_path: Path, features_path: Path, sha256: str | None = None) -> None:
        self.artifact_path, self.features_path = artifact_path, features_path
        self.sha256 = sha256
        self._adapter: Any = None
        self._recent: tuple[float, frozenset[str], list[dict[str, Any]]] | None = None

    def _predict(self, ids: Sequence[str], cutoff: datetime | None) -> list[dict[str, Any]]:
        if not self.artifact_path.exists() or not self.features_path.exists():
            raise AgentUnavailableError("intel artifact or features are not mounted")
        if self._adapter is None:
            if self.sha256:
                actual = hashlib.sha256(self.artifact_path.read_bytes()).hexdigest()
                if not hmac.compare_digest(actual, self.sha256.lower()):
                    raise AgentUnavailableError("intel artifact checksum mismatch")
            from app.adapters.intel_local import IntelLocalAdapter

            self._adapter = IntelLocalAdapter(self.artifact_path, self.features_path)
        recent = self._recent
        fresh = recent and time.monotonic() - recent[0] < FORECAST_TTL_S
        if cutoff is None and recent and fresh and recent[1] == frozenset(ids):
            return recent[2]
        rows: list[dict[str, Any]] = self._adapter.predict(list(ids), cutoff)
        if cutoff is None:
            self._recent = (time.monotonic(), frozenset(ids), rows)
        return rows

    async def predict(
        self, creator_ids: Sequence[str], feature_cutoff_at: datetime | None = None
    ) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._predict, creator_ids, feature_cutoff_at)


class HttpIntelPort:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.url, self.timeout = f"{base_url.rstrip('/')}/predict", timeout

    async def predict(
        self, creator_ids: Sequence[str], feature_cutoff_at: datetime | None = None
    ) -> list[dict[str, Any]]:
        body = {
            "creator_ids": list(creator_ids),
            "feature_cutoff_at": feature_cutoff_at.isoformat() if feature_cutoff_at else None,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = (await client.post(self.url, json=body)).raise_for_status()
        rows: list[dict[str, Any]] = response.json()["predictions"]
        return rows


class HttpAuditorPort:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.url, self.timeout = f"{base_url.rstrip('/')}/assess", timeout

    async def assess(
        self, brief_text: str, product_keywords: Sequence[str], creator_ids: Sequence[str]
    ) -> tuple[str, list[dict[str, Any]]]:
        body = {
            "brief_text": brief_text,
            "product_keywords": list(product_keywords),
            "creator_ids": list(creator_ids),
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            data = (await client.post(self.url, json=body)).raise_for_status().json()
        return data["auditor_version"], data["assessments"]


class AgentGateway:
    """Calls agents with a hard timeout and drops any row that violates its contract."""

    def __init__(
        self, intel: InfluencerIntelPort, auditor: CampaignAuditorPort, timeout: float
    ) -> None:
        self.intel, self.auditor, self.timeout = intel, auditor, timeout

    async def predict(
        self, creator_ids: Sequence[str], cutoff: datetime | None = None
    ) -> IntelPredictResponse:
        try:
            rows = await asyncio.wait_for(self.intel.predict(creator_ids, cutoff), self.timeout)
        except Exception as exc:
            log.warning("agent_failed", agent="influencer_intel", error=type(exc).__name__)
            raise AgentUnavailableError("influencer_intel") from exc
        good = _validated(rows, CreatorPrediction, "influencer_intel")
        kept = {p.creator_id for p in good}
        return IntelPredictResponse(
            predictions=good, dropped_creator_ids=[i for i in creator_ids if i not in kept]
        )

    async def closest_categories(self, brief: str) -> list[CategoryMatch] | None:
        """Kinds of creator by closeness to the brief; only an auditor with embeddings can say."""
        rank = getattr(self.auditor, "closest_categories", None)
        if rank is None:
            return None
        try:
            found: list[CategoryMatch] | None = await asyncio.wait_for(rank(brief), RANK_TIMEOUT_S)
            return found
        except Exception as exc:  # The question still works, in its default order.
            log.warning("category_ranking_failed", error=type(exc).__name__)
            return None

    async def assess(
        self, brief: str, keywords: Sequence[str], creator_ids: Sequence[str]
    ) -> AuditResponse:
        try:
            version, rows = await asyncio.wait_for(
                self.auditor.assess(brief, keywords, creator_ids), self.timeout
            )
        except Exception as exc:
            log.warning("agent_failed", agent="campaign_auditor", error=type(exc).__name__)
            raise AgentUnavailableError("campaign_auditor") from exc
        good = _validated(rows, CreatorAudit, "campaign_auditor")
        kept = {a.creator_id for a in good}
        return AuditResponse(
            auditor_version=version,
            assessments=good,
            dropped_creator_ids=[i for i in creator_ids if i not in kept],
        )


def _validated[T: (CreatorPrediction, CreatorAudit)](
    rows: list[dict[str, Any]], model: type[T], agent: str
) -> list[T]:
    good: dict[str, T] = {}
    for row in rows:
        try:
            item = model.model_validate(row)
        except ValidationError as exc:
            log.warning("invalid_agent_payload", agent=agent, errors=exc.error_count())
            continue
        good[item.creator_id] = item
    return list(good.values())


def build_gateway(s: Settings) -> AgentGateway:
    intel: InfluencerIntelPort
    auditor: CampaignAuditorPort
    if s.intel_adapter == "local":
        intel = LocalIntelPort(
            s.intel_artifact_path,
            s.data_dir / "youtube_in_features.parquet",
            s.intel_artifact_sha256,
        )
    elif s.intel_adapter == "http":
        intel = HttpIntelPort(s.intel_http_url, s.agent_timeout_seconds)
    else:
        intel = MockIntelAdapter()
    if s.auditor_adapter == "local":
        from app.adapters.auditor_local import AuditorLocalAdapter

        auditor = AuditorLocalAdapter(s.data_dir)
    elif s.auditor_adapter == "http":
        auditor = HttpAuditorPort(s.auditor_http_url, s.agent_timeout_seconds)
    else:
        auditor = MockAuditorAdapter()
    return AgentGateway(intel, auditor, s.agent_timeout_seconds)


@lru_cache
def get_gateway() -> AgentGateway:
    return build_gateway(get_settings())
