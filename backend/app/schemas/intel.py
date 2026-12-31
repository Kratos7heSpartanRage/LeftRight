"""Contract A: Influencer Intel."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field, model_validator

from app.schemas.common import Contract, CreatorId


class IntelPredictRequest(Contract):
    creator_ids: list[CreatorId] = Field(min_length=1, max_length=500)
    feature_cutoff_at: datetime | None = None


class CreatorPrediction(Contract):
    creator_id: CreatorId
    pred_views_low: float = Field(ge=0)
    pred_views_med: float = Field(ge=0)
    pred_views_high: float = Field(ge=0)
    pred_eng_low: float = Field(ge=0)
    pred_eng_med: float = Field(ge=0)
    pred_eng_high: float = Field(ge=0)
    uncertainty_score: float = Field(ge=0, le=10)
    model_version: str
    feature_cutoff_at: datetime
    top_feature_drivers: list[str] = Field(default_factory=list)
    sample_posts_used: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> CreatorPrediction:
        if not self.pred_views_low <= self.pred_views_med <= self.pred_views_high:
            raise ValueError("views interval is not ordered")
        if not self.pred_eng_low <= self.pred_eng_med <= self.pred_eng_high:
            raise ValueError("engagement interval is not ordered")
        if self.pred_eng_med > self.pred_views_med:
            raise ValueError("median engagement exceeds median views")
        return self


class IntelPredictResponse(Contract):
    predictions: list[CreatorPrediction]
    dropped_creator_ids: list[str] = Field(default_factory=list)
