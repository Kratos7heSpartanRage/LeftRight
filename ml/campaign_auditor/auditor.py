"""CampaignAuditor orchestrator returning exact Contract B JSON payloads."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import joblib

from .brand_fit import BrandFitScorer
from .isolation_forest import AnomalyScorer
from .rules import (
    PUBLIC_LIMITATIONS_NOTE,
    assert_non_accusatory,
    build_evidence_and_warnings,
    check_brand_safety,
)
from .schemas import AuditAssessment, AuditorResponse, CreatorAuditInput

AUDITOR_VERSION = "audit_iforest_minilm_v1.0"


class CampaignAuditor:
    """Agent 3 combining unsupervised Isolation Forest, MiniLM fit, and safety rules."""

    def __init__(
        self,
        *,
        anomaly_scorer: AnomalyScorer | None = None,
        brand_fit_scorer: BrandFitScorer | None = None,
        custom_safety_blocklist: tuple[str, ...] | None = None,
        version: str = AUDITOR_VERSION,
    ) -> None:
        self.anomaly_scorer = anomaly_scorer or AnomalyScorer()
        self.brand_fit_scorer = brand_fit_scorer or BrandFitScorer()
        self.custom_safety_blocklist = custom_safety_blocklist
        self.version = version

    def fit(self, baseline_creators: Sequence[CreatorAuditInput]) -> CampaignAuditor:
        """Fit anomaly baseline strictly on training/pre-cutoff creators (zero leakage)."""
        self.anomaly_scorer.fit(baseline_creators)
        return self

    def assess_batch(
        self,
        *,
        brief_text: str,
        creators: Sequence[CreatorAuditInput],
        product_keywords: Sequence[str] | None = None,
        brief_embedding: Sequence[float] | None = None,
    ) -> AuditorResponse:
        """Assess a batch of creators and return a Contract B ``AuditorResponse``."""
        if not creators:
            return AuditorResponse(auditor_version=self.version, assessments=[])

        fit_scores = self.brand_fit_scorer.score_batch(
            brief_text,
            [c.sample_text for c in creators],
            brief_embedding=brief_embedding,
            creator_embeddings=[c.embedding for c in creators],
            product_keywords=product_keywords,
        )

        assessments: list[AuditAssessment] = []
        decisions = self.anomaly_scorer.decisions(creators)
        for creator, (fit_score, fit_method), decision in zip(
            creators, fit_scores, decisions, strict=True
        ):
            reliability, severity, indicators = self.anomaly_scorer.score(creator, decision)
            safety_pass, matched_terms = check_brand_safety(
                creator.sample_text,
                custom_blocklist=self.custom_safety_blocklist,
            )
            evidence, warnings = build_evidence_and_warnings(
                tier=creator.tier,
                brand_fit_score=fit_score,
                brand_fit_method=fit_method,
                anomaly_severity=severity,
                anomaly_indicators=indicators,
                safety_pass=safety_pass,
                matched_safety_terms=matched_terms,
                sample_posts_used=creator.sample_posts_used,
            )
            # Enforce non-accusatory language invariant on every single response.
            assert_non_accusatory([*evidence, *warnings])

            # Confidence blends sample maturity and embedding availability.
            sample_conf = min(1.0, max(0.35, creator.sample_posts_used / 20.0))
            method_conf = 0.90 if fit_method == "minilm_cosine" else 0.72
            confidence = round(float(0.6 * sample_conf + 0.4 * method_conf), 2)

            assessments.append(
                AuditAssessment(
                    creator_id=creator.creator_id,
                    reliability_score=reliability,
                    anomaly_severity=severity,
                    brand_fit_score=fit_score,
                    safety_pass=safety_pass,
                    anomaly_indicators=indicators,
                    evidence=evidence,
                    warnings=warnings,
                    confidence=confidence,
                    limitations=PUBLIC_LIMITATIONS_NOTE,
                )
            )

        return AuditorResponse(auditor_version=self.version, assessments=assessments)

    def save(self, artifact_path: str | Path) -> None:
        """Persist fitted IsolationForest scaler & tier stats (zero PyTorch)."""
        path = Path(artifact_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "version": self.version,
                "anomaly_scorer": self.anomaly_scorer,
            },
            path,
        )

    @classmethod
    def load(cls, artifact_path: str | Path) -> CampaignAuditor:
        """Load a previously saved ``CampaignAuditor`` baseline artifact."""
        payload = joblib.load(artifact_path)
        return cls(
            anomaly_scorer=payload["anomaly_scorer"],
            version=str(payload.get("version", AUDITOR_VERSION)),
        )
