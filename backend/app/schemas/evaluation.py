"""Operation 10: baseline comparison."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import Field, model_validator

from app.schemas.campaign import MAX_BUDGET_INR, MIN_BUDGET_INR
from app.schemas.common import Contract, PricingRegime
from app.schemas.plan import PlanSummary


class Check4Selector(Contract):
    budget_inr: int = Field(default=1_000_000, ge=MIN_BUDGET_INR, le=MAX_BUDGET_INR)
    pricing_regime: PricingRegime = "india_2026_midmarket"
    cutoff: date | None = None


class BaselineCompareRequest(Contract):
    plan_id: str | None = None
    check4: Check4Selector | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> BaselineCompareRequest:
        if (self.plan_id is None) == (self.check4 is None):
            raise ValueError("provide exactly one of plan_id or check4")
        return self


class BaselineCompareResponse(Contract):
    comparison_type: Literal["predicted_plan", "historical_backtest"]
    plan: PlanSummary | None = None
    baseline: PlanSummary | None = None
    baseline_creators: list[str] = Field(default_factory=list)
    lift_pct: dict[str, float | None] = Field(default_factory=dict)
    backtest: dict[str, Any] | None = None
    disclaimer: str
