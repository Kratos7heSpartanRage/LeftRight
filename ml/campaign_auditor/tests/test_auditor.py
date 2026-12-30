"""Unit tests for Campaign Auditor (Contract B, privacy, non-accusatory wording, Parquet ETL)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from ml.campaign_auditor import CampaignAuditor, CreatorAuditInput
from ml.campaign_auditor.brand_fit import BrandFitScorer, cosine_from_vectors
from ml.campaign_auditor.fixtures import (
    SIMULATED_KEYWORDS,
    SIMULATED_SUNSCREEN_BRIEF,
    get_simulated_12_creators,
)
from ml.campaign_auditor.isolation_forest import build_creator_features_from_parquets
from ml.campaign_auditor.rules import FORBIDDEN_ACCUSATORY_TERMS, assert_non_accusatory


def test_contract_b_schema_and_disagreement_flag() -> None:
    creators = get_simulated_12_creators()
    auditor = CampaignAuditor().fit(creators)
    resp = auditor.assess_batch(
        brief_text=SIMULATED_SUNSCREEN_BRIEF,
        creators=creators,
        product_keywords=SIMULATED_KEYWORDS,
    )

    assert resp.auditor_version == "audit_iforest_minilm_v1.0"
    assert len(resp.assessments) == 12
    by_id = {a.creator_id: a for a in resp.assessments}

    # Bounds & non-accusatory wording check across every creator.
    for a in resp.assessments:
        assert 0.0 <= a.reliability_score <= 1.0
        assert 0.0 <= a.brand_fit_score <= 1.0
        assert a.anomaly_severity in {"low", "medium", "high"}
        assert "public post counts" in a.limitations.lower()
        assert_non_accusatory([*a.evidence, *a.warnings])

    # Key disagreement creator (CR-06): high skincare fit, YET flagged high anomaly.
    cr6 = by_id["cr_in_006"]
    assert cr6.anomaly_severity == "high"
    assert cr6.reliability_score < 0.65
    assert cr6.brand_fit_score > by_id["cr_in_010"].brand_fit_score
    assert len(cr6.warnings) >= 1

    # Star dermatology creator (CR-05) beats off-topic gaming creator (CR-10).
    assert by_id["cr_in_005"].brand_fit_score > by_id["cr_in_010"].brand_fit_score
    assert by_id["cr_in_005"].anomaly_severity == "low"
    assert by_id["cr_in_005"].safety_pass is True


def test_safety_gate_hard_fails_without_accusations() -> None:
    creators = get_simulated_12_creators()
    auditor = CampaignAuditor().fit(creators)
    unsafe = CreatorAuditInput(
        creator_id="cr_in_999",
        tier="micro",
        sample_text="Best sunscreen deal plus online gambling promo link in bio!",
        sample_posts_used=20,
        engagement_per_view=0.065,
        comment_to_like_ratio=0.022,
        view_spike_cv=0.55,
    )
    resp = auditor.assess_batch(
        brief_text=SIMULATED_SUNSCREEN_BRIEF,
        creators=[unsafe],
        product_keywords=SIMULATED_KEYWORDS,
    )
    assessment = resp.assessments[0]
    assert assessment.safety_pass is False
    assert any("brand-safety" in w.lower() for w in assessment.warnings)
    assert_non_accusatory([*assessment.evidence, *assessment.warnings])


def test_assert_non_accusatory_catches_forbidden_words() -> None:
    for term in FORBIDDEN_ACCUSATORY_TERMS[:4]:
        with pytest.raises(ValueError):
            assert_non_accusatory([f"This creator has {term} engagement."])


def test_minilm_cosine_scoring_without_pytorch() -> None:
    scorer = BrandFitScorer()
    results = scorer.score_batch(
        "skincare sunscreen",
        ["doc a", "doc b"],
        brief_embedding=[1.0, 0.0, 0.0],
        creator_embeddings=[[0.9, 0.1, 0.0], None],
    )
    assert results[0][1] == "minilm_cosine"
    assert results[0][0] == pytest.approx(cosine_from_vectors([1.0, 0.0, 0.0], [0.9, 0.1, 0.0]))
    assert results[1][1] == "tfidf_lexical_fallback"


def test_parquet_intake_and_privacy_rejection(tmp_path: Path) -> None:
    creators_df = pd.DataFrame(
        [
            {"creator_id": "cr_in_1", "tier": "micro", "primary_topic_slug": "skincare"},
            {"creator_id": "cr_in_2", "tier": "micro", "primary_topic_slug": "tech"},
            {"creator_id": "cr_in_3", "tier": "micro", "primary_topic_slug": "skincare"},
        ]
    )
    posts_df = pd.DataFrame(
        [
            {
                "creator_id": "cr_in_1",
                "published_at": "2026-09-01T00:00:00Z",
                "views_count": 10000,
                "likes_count": 600,
                "comments_count": 20,
                "title": "Gel sunscreen SPF 50 test",
            },
            {
                "creator_id": "cr_in_2",
                "published_at": "2026-09-05T00:00:00Z",
                "views_count": 15000,
                "likes_count": 500,
                "comments_count": 15,
                "title": "Laptop CPU benchmark",
            },
            {
                "creator_id": "cr_in_3",
                "published_at": "2026-09-08T00:00:00Z",
                "views_count": 12000,
                "likes_count": 720,
                "comments_count": 25,
                "title": "Skincare sunscreen routine India",
            },
        ]
    )
    c_path = tmp_path / "youtube_in_creators.parquet"
    p_path = tmp_path / "youtube_in_posts.parquet"
    creators_df.to_parquet(c_path, index=False)
    posts_df.to_parquet(p_path, index=False)

    items = build_creator_features_from_parquets(
        c_path,
        p_path,
        cutoff_at=pd.Timestamp("2026-11-01T00:00:00Z"),
    )
    assert len(items) == 3
    auditor = CampaignAuditor().fit(items)
    resp = auditor.assess_batch(
        brief_text=SIMULATED_SUNSCREEN_BRIEF,
        creators=items,
        product_keywords=SIMULATED_KEYWORDS,
    )
    assert len(resp.assessments) == 3

    # Must reject Parquets containing raw handles/channel_id.
    leaked_df = creators_df.assign(handle="@real_creator_handle")
    leaked_path = tmp_path / "leaked.parquet"
    leaked_df.to_parquet(leaked_path, index=False)
    with pytest.raises(ValueError, match="Privacy check failed"):
        build_creator_features_from_parquets(leaked_path, p_path)
