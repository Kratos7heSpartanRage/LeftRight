"""Contract B: Campaign Auditor."""

from __future__ import annotations

from pydantic import Field

from app.schemas.common import Contract, CreatorId, Severity, Unit


class AuditRequest(Contract):
    brief_text: str = Field(min_length=1, max_length=2000)
    product_keywords: list[str] = Field(default_factory=list, max_length=20)
    creator_ids: list[CreatorId] = Field(min_length=1, max_length=500)


class AnomalyIndicator(Contract):
    metric: str
    observed: float
    tier_median: float
    z_score: float


class CreatorAudit(Contract):
    creator_id: CreatorId
    reliability_score: Unit
    anomaly_severity: Severity
    brand_fit_score: Unit
    safety_pass: bool
    anomaly_indicators: list[AnomalyIndicator] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    confidence: Unit | None = None
    limitations: str | None = None


class AuditResponse(Contract):
    auditor_version: str
    assessments: list[CreatorAudit]
    dropped_creator_ids: list[str] = Field(default_factory=list)
