"""Campaign Auditor (Agent 3) — Contract B implementation for Spend It Right.

Unsupervised statistical anomaly indicators (Isolation Forest + peer-tier z-scores),
offline MiniLM brand-fit scoring (lean zero-PyTorch runtime), and deterministic
non-accusatory safety/review rules.
"""

from .auditor import AUDITOR_VERSION, CampaignAuditor
from .schemas import (
    AnomalyIndicator,
    AuditAssessment,
    AuditorResponse,
    CreatorAuditInput,
)

__all__ = [
    "AUDITOR_VERSION",
    "AnomalyIndicator",
    "AuditAssessment",
    "AuditorResponse",
    "CampaignAuditor",
    "CreatorAuditInput",
]
