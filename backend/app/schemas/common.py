"""Shared contract primitives."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


Tier = Literal["nano", "micro", "mid_tier", "macro", "mega", "unknown"]
Direction = Literal["rising", "stable", "declining"]
Severity = Literal["low", "medium", "high"]
PricingRegime = Literal[
    "india_2026_midmarket", "india_2026_agency_premium", "india_2026_view_linear"
]
ObjectiveMode = Literal["balanced", "max_reach", "max_engagement", "trend_focused"]
CreatorId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Unit = Annotated[float, Field(ge=0.0, le=1.0)]


class Interval(Contract):
    low: float = Field(ge=0)
    median: float = Field(ge=0)
    high: float = Field(ge=0)


class Problem(BaseModel):
    """RFC 7807 problem document."""

    model_config = ConfigDict(extra="allow")

    type: str
    title: str
    status: int
    detail: str
    instance: str
    error_code: str
    request_id: str | None = None
