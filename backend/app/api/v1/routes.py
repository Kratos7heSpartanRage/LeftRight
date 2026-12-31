"""The ``/api/v1`` operations: the ten contract ones plus plan streaming and the budget curve."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.adapters.gateway import AgentGateway, get_gateway
from app.adapters.ports import AgentUnavailableError
from app.core.db import SessionDep, get_sessionmaker
from app.core.errors import AppError, problem_body
from app.core.ids import new_id
from app.core.security import SettingsDep, llm_rate_limit, require_workspace_key
from app.repositories import plans as plan_repo
from app.schemas.auditor import AuditRequest, AuditResponse
from app.schemas.campaign import CampaignDetail, CampaignResponse, ParseRequest, ProductCategory
from app.schemas.common import Problem
from app.schemas.evaluation import (
    BaselineCompareRequest,
    BaselineCompareResponse,
    Check4Selector,
)
from app.schemas.intel import IntelPredictRequest, IntelPredictResponse
from app.schemas.plan import (
    BudgetCurveResponse,
    ExplainResponse,
    GeneratePlanRequest,
    PlanResponse,
    RevisePlanRequest,
)
from app.schemas.trend import TrendsResponse
from app.services.goal_parser.parser import parse_goal
from app.services.orchestrator.planner import Planner
from app.services.trend_scout.service import forecast_category

log = structlog.get_logger()
ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": Problem, "description": text}
    for code, text in {
        401: "Workspace key required",
        404: "Not found",
        409: "Clarification required",
        410: "Evidence expired",
        422: "Invalid or infeasible request",
        429: "Rate limited",
        503: "Dependency unavailable",
    }.items()
}
router = APIRouter(responses=ERRORS)
write = [Depends(require_workspace_key)]
costly = [Depends(require_workspace_key), Depends(llm_rate_limit)]
GatewayDep = Annotated[AgentGateway, Depends(get_gateway)]


def get_planner(session: SessionDep, gateway: GatewayDep, settings: SettingsDep) -> Planner:
    return Planner(session, gateway, settings)


PlannerDep = Annotated[Planner, Depends(get_planner)]


@router.post(
    "/campaigns/parse", status_code=201, dependencies=costly, tags=["campaigns"],
    operation_id="parseCampaign",
)  # fmt: skip
async def parse_campaign(
    body: ParseRequest, session: SessionDep, settings: SettingsDep, gateway: GatewayDep
) -> CampaignResponse:
    goal = await parse_goal(settings, body.brief, body.clarifications, gateway.closest_categories)
    campaign = CampaignResponse(
        campaign_id=new_id("cmp"),
        parser_source=goal.source,
        parser_latency_ms=goal.latency_ms,
        status="needs_clarification" if goal.questions else "ready_to_optimize",
        raw_brief=body.brief,
        campaign_spec=goal.spec,
        inferred_defaults=goal.defaults,
        follow_up_questions=goal.questions,
        parser_notes=goal.notes,
    )
    await plan_repo.save_campaign(session, campaign)
    return campaign


@router.get("/campaigns/{campaign_id}", tags=["campaigns"], operation_id="getCampaign")
async def get_campaign(campaign_id: str, session: SessionDep) -> CampaignDetail:
    return await plan_repo.get_campaign(session, campaign_id)


@router.get("/trends", tags=["trends"], operation_id="getTrends")
async def get_trends(
    session: SessionDep,
    category: ProductCategory | None = None,
    horizon_weeks: Annotated[int, Query(ge=1, le=12)] = 4,
    as_of: date | None = None,
) -> TrendsResponse:
    day = as_of or datetime.now(UTC).date()
    return TrendsResponse(
        category=category,
        horizon_weeks=horizon_weeks,
        as_of=day,
        trends=await forecast_category(session, category, day, horizon_weeks),
    )


def _agent_down(exc: AgentUnavailableError) -> AppError:
    return AppError(503, "AGENT_DEGRADED", "This agent is unavailable.", degraded_agents=[str(exc)])


@router.post(
    "/agents/intel/predict", dependencies=write, tags=["agents"], operation_id="predictIntel"
)
async def predict_intel(body: IntelPredictRequest, gateway: GatewayDep) -> IntelPredictResponse:
    try:
        return await gateway.predict(body.creator_ids, body.feature_cutoff_at)
    except AgentUnavailableError as exc:
        raise _agent_down(exc) from exc


@router.post(
    "/agents/auditor/assess", dependencies=write, tags=["agents"], operation_id="assessCreators"
)
async def assess_creators(body: AuditRequest, gateway: GatewayDep) -> AuditResponse:
    try:
        return await gateway.assess(body.brief_text, body.product_keywords, body.creator_ids)
    except AgentUnavailableError as exc:
        raise _agent_down(exc) from exc


@router.post(
    "/campaigns/{campaign_id}/plans", dependencies=costly, tags=["plans"],
    operation_id="generatePlan",
)  # fmt: skip
async def generate_plan(
    campaign_id: str, body: GeneratePlanRequest, planner: PlannerDep
) -> PlanResponse:
    return await planner.generate(campaign_id, body)


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post(
    "/campaigns/{campaign_id}/plans/stream", dependencies=costly, tags=["plans"],
    operation_id="streamPlan", response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Progress events"}},
)  # fmt: skip
async def stream_plan(
    campaign_id: str,
    body: GeneratePlanRequest,
    request: Request,
    gateway: GatewayDep,
    settings: SettingsDep,
) -> StreamingResponse:
    """Generate a plan and report each stage as it really finishes.

    Events: ``stage`` (``{stage, ms, ...facts}``), then ``done`` (``{plan_id}``) or ``problem`` (the
    same document the plain endpoint returns). Read the plan with ``GET /plans/{plan_id}``.
    """

    async def events() -> AsyncIterator[str]:
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        start = time.perf_counter()

        def emit(stage: str, facts: dict[str, Any]) -> None:
            ms = round((time.perf_counter() - start) * 1000)
            queue.put_nowait(_sse("stage", {"stage": stage, "ms": ms, **facts}))

        async def work() -> None:
            try:
                async with get_sessionmaker()() as session:
                    plan = await Planner(session, gateway, settings).generate(
                        campaign_id, body, emit
                    )
                queue.put_nowait(_sse("done", {"plan_id": plan.plan_id}))
            except AppError as exc:
                document = problem_body(
                    request, exc.status, exc.error_code, exc.detail, **exc.extra
                )
                queue.put_nowait(_sse("problem", document))
            except Exception as exc:
                log.exception("plan_stream_failed", error=type(exc).__name__)
                document = problem_body(
                    request, 500, "INTERNAL_ERROR", "Unexpected error. Quote the request_id."
                )
                queue.put_nowait(_sse("problem", document))
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(work())
        try:
            while (item := await queue.get()) is not None:
                yield item
        finally:  # The browser left: stop working on its plan.
            task.cancel()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/plans/{plan_id}/budget-curve", tags=["plans"], operation_id="getBudgetCurve")
async def get_budget_curve(plan_id: str, planner: PlannerDep) -> BudgetCurveResponse:
    return await planner.curve(plan_id)


@router.get("/plans/{plan_id}", tags=["plans"], operation_id="getPlan")
async def get_plan(plan_id: str, planner: PlannerDep) -> PlanResponse:
    return await planner.get(plan_id)


@router.get("/plans/{plan_id}/explain/{creator_id}", tags=["plans"], operation_id="explainCreator")
async def explain_creator(plan_id: str, creator_id: str, planner: PlannerDep) -> ExplainResponse:
    return await planner.explain(plan_id, creator_id)


@router.post(
    "/plans/{plan_id}/revise", dependencies=costly, tags=["plans"], operation_id="revisePlan"
)
async def revise_plan(plan_id: str, body: RevisePlanRequest, planner: PlannerDep) -> PlanResponse:
    return await planner.revise(plan_id, body)


@lru_cache(maxsize=1)
def _read_check4(path: Path, _mtime: float) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _check4(directory: Path, sel: Check4Selector) -> BaselineCompareResponse:
    path = directory / "validation_check_4.json"
    if not path.exists():
        raise AppError(404, "BACKTEST_NOT_FOUND", "Check 4 has not been run. Use make eval-check4.")
    data = _read_check4(path, path.stat().st_mtime)
    scenario = next(
        (
            s
            for s in data["scenarios"]
            if s["budget_inr"] == sel.budget_inr and s["pricing_regime"] == sel.pricing_regime
        ),
        None,
    )
    if scenario is None:
        raise AppError(404, "BACKTEST_NOT_FOUND", "No Check 4 run for this budget and regime.")
    if sel.cutoff is not None:
        cells = [c for c in scenario["cells"] if c["cutoff"] == sel.cutoff.isoformat()]
        if not cells:
            raise AppError(404, "BACKTEST_NOT_FOUND", "No Check 4 run for this cutoff.")
        scenario = {**scenario, "cells": cells}
    return BaselineCompareResponse(
        comparison_type="historical_backtest", backtest=scenario, disclaimer=data["disclaimer"]
    )


@router.post(
    "/evaluations/baseline-compare", dependencies=write, tags=["evaluations"],
    operation_id="compareBaseline",
)  # fmt: skip
async def compare_baseline(
    body: BaselineCompareRequest, planner: PlannerDep, settings: SettingsDep
) -> BaselineCompareResponse:
    if body.check4 is not None:
        return _check4(settings.evaluation_dir, body.check4)
    assert body.plan_id is not None
    return await planner.compare_baseline(body.plan_id)
