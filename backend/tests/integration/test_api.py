"""All ten operations against real PostgreSQL, plus failure injection."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.gateway import AgentGateway, get_gateway
from app.adapters.mocks import MOCK_CREATORS, MockAuditorAdapter, MockIntelAdapter
from app.core.config import Settings, get_settings
from app.core.security import limiter
from app.models.tables import Creator, OptimizationRun, SelectedAllocation, TopicTrendRow
from app.seed import sync_engine

BRIEF = (
    "We are launching a premium sunscreen for college students in India. We have ₹10 lakh and "
    "want to maximize engagement and reach over the next month. Avoid suspicious engagement."
)
API = "/api/v1"


async def make_plan(client, brief=BRIEF, **body):
    c = (await client.post(f"{API}/campaigns/parse", json={"brief": brief})).json()
    r = await client.post(f"{API}/campaigns/{c['campaign_id']}/plans", json=body)
    return c, r


async def test_goal_to_plan_to_pushback(client):
    campaign, r = await make_plan(client)
    assert r.status_code == 200, r.text
    plan = r.json()
    s = plan["summary"]
    assert s["total_spend_inr"] <= 1_000_000
    assert s["budget_utilization_pct"] > 95
    flags = plan["provenance_flags"]
    assert flags["creators_are_simulated"]
    assert flags["pricing_is_simulated"]
    assert flags["trends_simulated"]
    assert plan["narrative"]["executive_summary"]
    assert {e["creator_id"] for e in plan["exclusions"] if e["agent_disagreement"]} == {
        "cr_in_006",
        "cr_in_012",
    }

    fetched = (await client.get(f"{API}/plans/{plan['plan_id']}")).json()
    assert fetched == plan

    r = await client.post(
        f"{API}/plans/{plan['plan_id']}/revise",
        json={"revision_prompt": "Reduce the budget to ₹6 lakh"},
    )
    child = r.json()
    assert r.status_code == 200, r.text
    assert (child["version"], child["parent_plan_id"]) == (2, plan["plan_id"])
    assert child["summary"]["total_spend_inr"] <= 600_000
    assert (plan["changes"], plan["objective_mode"]) == (None, "balanced")
    assert child["changes"]["budget_inr"] == 600_000
    assert child["delta_vs_parent"]["spend_delta_inr"] == (
        child["summary"]["total_spend_inr"] - s["total_spend_inr"]
    )
    # CR-07 costs Rs 2.2L: over the 35% cap at Rs 6L, so the API explains and offers a fix.
    force = {"force_include_creator_ids": ["cr_in_007"]}
    child_url = f"{API}/plans/{child['plan_id']}/revise"
    r = await client.post(child_url, json={"patch": force})
    assert r.json()["error_code"] == "OPTIMIZATION_INFEASIBLE"
    assert r.json()["slack_diagnosis"]["single_creator_cap_inr"] == 10_000
    fix = r.json()["recovery_patches"][0]["patch"]
    grandchild = await client.post(child_url, json={"patch": {**force, **fix}})
    assert grandchild.json()["version"] == 3
    assert "cr_in_007" in [a["creator_id"] for a in grandchild.json()["allocations"]]
    assert (await client.get(f"{API}/plans/{plan['plan_id']}")).json() == plan  # immutable

    detail = (await client.get(f"{API}/campaigns/{campaign['campaign_id']}")).json()
    assert detail["plan_ids"][:2] == [plan["plan_id"], child["plan_id"]]


async def test_explain_and_guardrail_override(client):
    _, r = await make_plan(client)
    pid = r.json()["plan_id"]
    out = (await client.get(f"{API}/plans/{pid}/explain/cr_in_007")).json()
    assert not out["selected"]
    assert out["counterfactual_if_forced"]["feasible"]
    chosen = r.json()["allocations"][0]["creator_id"]
    out = (await client.get(f"{API}/plans/{pid}/explain/{chosen}")).json()
    assert out["counterfactual_if_removed"]
    assert (await client.get(f"{API}/plans/{pid}/explain/nobody")).status_code == 404

    url = f"{API}/plans/{pid}/revise"
    forced = {"force_include_creator_ids": ["cr_in_006"]}
    blocked = await client.post(url, json={"patch": forced})
    assert blocked.json()["error_code"] == "GUARDRAIL_OVERRIDE_REQUIRED"
    ok = await client.post(url, json={"patch": {**forced, "override_guardrails": True}})
    flagged = next(a for a in ok.json()["allocations"] if a["creator_id"] == "cr_in_006")
    assert flagged["guardrail_overridden"]
    unsafe = await client.post(
        url,
        json={"patch": {"force_include_creator_ids": ["cr_in_027"], "override_guardrails": True}},
    )
    assert unsafe.json()["error_code"] == "SAFETY_GATE_NOT_OVERRIDABLE"
    vague = await client.post(url, json={"revision_prompt": "make it nicer"})
    assert vague.json()["error_code"] == "REVISION_NOT_UNDERSTOOD"


async def test_clarification_flow(client):
    brief = "Launching a sunscreen for college students in India — help me plan creators."
    c, r = await make_plan(client, brief)
    assert c["status"] == "needs_clarification"
    assert (r.status_code, r.json()["error_code"]) == (409, "CAMPAIGN_NEEDS_CLARIFICATION")
    c = await client.post(
        f"{API}/campaigns/parse", json={"brief": brief, "clarifications": {"budget_inr": 1_000_000}}
    )
    assert c.status_code == 201
    assert c.json()["status"] == "ready_to_optimize"


async def test_infeasible_requests_return_patches_that_work(client):
    c, _ = await make_plan(client)
    url = f"{API}/campaigns/{c['campaign_id']}/plans"
    strict = {"min_creators": 10, "budget_inr": 200_000}
    r = await client.post(url, json={"override_constraints": strict})
    p = r.json()
    assert (r.status_code, r.headers["content-type"]) == (422, "application/problem+json")
    assert p["error_code"] == "OPTIMIZATION_INFEASIBLE"
    assert p["slack_diagnosis"]
    assert p["recovery_patches"]
    for patch in p["recovery_patches"]:
        fixed = await client.post(url, json={"override_constraints": {**strict, **patch["patch"]}})
        assert fixed.status_code == 200, fixed.text
    few = await client.post(url, json={"override_constraints": {"min_brand_fit": 0.95}})
    assert few.json()["error_code"] == "INSUFFICIENT_ELIGIBLE_CREATORS"
    assert few.json()["pruned_by_guardrail"]["BRAND_FIT_BELOW_MIN"] > 20


async def test_trends_agents_and_baseline(client):
    r = (await client.get(f"{API}/trends", params={"category": "beauty_skincare"})).json()
    assert len(r["trends"]) == 9
    assert all(t["is_simulated"] and t["sources"] == ["simulated"] for t in r["trends"])
    old = await client.get(f"{API}/trends", params={"as_of": "2015-01-01"})
    assert {t["error_code"] for t in old.json()["trends"]} == {"TREND_COLD_START"}

    ids = {"creator_ids": ["cr_in_001"]}
    r = await client.post(f"{API}/agents/intel/predict", json=ids)
    assert r.json()["predictions"][0]["pred_views_med"] == 87_180
    r = await client.post(f"{API}/agents/auditor/assess", json={**ids, "brief_text": "sunscreen"})
    assert r.json()["assessments"][0]["brand_fit_score"] == 0.89

    _, plan = await make_plan(client)
    r = await client.post(
        f"{API}/evaluations/baseline-compare", json={"plan_id": plan.json()["plan_id"]}
    )
    assert r.json()["lift_pct"]["engagement_median"] > 0
    assert (await client.post(f"{API}/evaluations/baseline-compare", json={})).status_code == 422


class Down:
    async def predict(self, *a):
        raise RuntimeError("boom")

    async def assess(self, *a):
        raise RuntimeError("boom")


async def test_agent_outage_uses_cached_evidence(client):
    c, first = await make_plan(client)
    url = f"{API}/campaigns/{c['campaign_id']}/plans"
    for gw, name in (
        (AgentGateway(Down(), MockAuditorAdapter(), 1), "influencer_intel"),
        (AgentGateway(MockIntelAdapter(), Down(), 1), "campaign_auditor"),
    ):
        client.app.dependency_overrides[get_gateway] = lambda gw=gw: gw
        r = await client.post(url, json={})
        assert r.status_code == 200, r.text
        assert r.json()["provenance_flags"]["degraded_agents"] == [name]
        assert r.json()["summary"] == first.json()["summary"]


async def test_auditor_outage_without_cache_fails_closed(client):
    client.app.dependency_overrides[get_gateway] = lambda: AgentGateway(
        MockIntelAdapter(), Down(), 1
    )
    _, r = await make_plan(client)
    assert (r.status_code, r.json()["error_code"]) == (503, "AGENT_DEGRADED")


async def test_workspace_key_rate_limit_and_input_limits(client):
    client.app.dependency_overrides[get_settings] = lambda: Settings(
        demo_workspace_key="secret", rate_limit_llm_per_minute=2
    )
    limiter.reset()
    url, body = f"{API}/campaigns/parse", {"brief": BRIEF}
    assert (await client.post(url, json=body)).status_code == 401
    headers = {"X-Demo-Workspace-Key": "secret"}
    codes = [(await client.post(url, json=body, headers=headers)).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
    limiter.reset()
    client.app.dependency_overrides.clear()
    assert (await client.post(url, json={"brief": "x" * 2001})).status_code == 422
    assert (await client.post(url, content=b"x" * 300_000)).status_code == 413
    bad = await client.post(url, json={"brief": BRIEF, "surprise": 1})
    assert bad.json()["error_code"] == "REQUEST_VALIDATION_FAILED"


async def test_probes_and_missing_ids(client):
    assert (await client.get("/health")).json() == {"status": "ok"}
    ready = await client.get("/ready")
    assert ready.json()["status"] == "ready"
    assert ready.headers["x-request-id"]
    for path in ("campaigns/none", "plans/none"):
        assert (await client.get(f"{API}/{path}")).status_code == 404


async def test_database_refuses_an_over_budget_plan(client):
    _, r = await make_plan(client)
    with Session(sync_engine()) as s, pytest.raises(IntegrityError, match="within_budget"):
        s.execute(
            update(OptimizationRun)
            .where(OptimizationRun.plan_id == r.json()["plan_id"])
            .values(total_spend_inr=OptimizationRun.budget_inr + 1)
        )


async def test_expired_youtube_data_is_hidden_then_purged(client):
    from pipelines.compliance.purge_expired_youtube import purge

    _, r = await make_plan(client)
    plan = r.json()
    victim = plan["allocations"][0]["creator_id"]
    past = datetime.now(UTC) - timedelta(minutes=1)
    with Session(sync_engine()) as s, s.begin():
        s.execute(update(Creator).where(Creator.creator_id == victim).values(expires_at=past))
        s.execute(
            update(OptimizationRun)
            .where(OptimizationRun.plan_id == plan["plan_id"])
            .values(evidence_expires_at=past)
        )
    url = f"{API}/plans/{plan['plan_id']}"
    revised = await client.post(f"{url}/revise", json={"patch": {"budget_inr": 600_000}})
    assert (revised.status_code, revised.json()["error_code"]) == (410, "EVIDENCE_EXPIRED")
    _, fresh = await make_plan(client)
    assert victim not in fresh.text

    with Session(sync_engine()) as s, s.begin():
        now = datetime.now(UTC)
        assert purge(s, now, dry_run=True) == {"creators": 1, "plans": 1}
        assert s.get(Creator, victim) is not None
        purge(s, now)
        assert purge(s, now) == {"creators": 0, "plans": 0}
        assert not s.scalars(
            select(SelectedAllocation).where(SelectedAllocation.creator_id == victim)
        ).all()
        dump = s.scalar(
            text("SELECT row_to_json(r)::text FROM optimization_runs r WHERE plan_id = :p"),
            {"p": plan["plan_id"]},
        )
        assert victim not in dump
    assert (await client.get(url)).status_code == 410
    from app import seed

    seed.main()  # Restore the simulated creator for other tests in this worker.


def test_real_trends_replace_simulated_rows(database):
    from pipelines.etl.trend_store import upsert_weekly

    week = date(2026, 1, 5)
    with Session(sync_engine()) as s:
        upsert_weekly(s, "yoga_routine", "wikimedia_views", {week: 10.0})
        upsert_weekly(s, "yoga_routine", "gtrends_index", {week: 50.0})
        upsert_weekly(s, "yoga_routine", "wikimedia_views", {week: 12.0})
        rows = s.scalars(
            select(TopicTrendRow).where(TopicTrendRow.topic_slug == "yoga_routine")
        ).all()
        assert [(r.wikimedia_views, r.gtrends_index, r.is_simulated) for r in rows] == [
            (12.0, 50.0, False)
        ]
        s.rollback()


def sse(text):
    events = []
    for block in text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


async def test_streamed_plan_reports_real_stages_then_the_plan(client):
    c = (await client.post(f"{API}/campaigns/parse", json={"brief": BRIEF})).json()
    r = await client.post(f"{API}/campaigns/{c['campaign_id']}/plans/stream", json={})
    assert r.headers["content-type"].startswith("text/event-stream")
    events = sse(r.text)
    stages = {d["stage"]: d for n, d in events if n == "stage"}
    assert set(stages) == {
        "pool", "trend_scout", "influencer_intel", "campaign_auditor", "guardrails", "optimizer"
    }  # fmt: skip
    assert stages["pool"]["creators"] == len(MOCK_CREATORS)
    assert 0 < stages["guardrails"]["eligible"] < len(MOCK_CREATORS)
    assert events[-1][0] == "done"
    plan = (await client.get(f"{API}/plans/{events[-1][1]['plan_id']}")).json()
    assert stages["optimizer"]["creators"] == plan["summary"]["creators_selected"]


async def test_streamed_plan_reports_problems_like_the_plain_endpoint(client):
    r = await client.post(f"{API}/campaigns/cmp_missing/plans/stream", json={})
    ((name, document),) = sse(r.text)
    assert (name, document["status"], document["title"]) == ("problem", 404, "Campaign Not Found")

    brief = "Launching a sunscreen for students, budget ₹50,000"
    c = (await client.post(f"{API}/campaigns/parse", json={"brief": brief})).json()
    body = {"override_constraints": {"min_creators": 10}}
    plain = await client.post(f"{API}/campaigns/{c['campaign_id']}/plans", json=body)
    streamed = await client.post(f"{API}/campaigns/{c['campaign_id']}/plans/stream", json=body)
    name, document = sse(streamed.text)[-1]
    assert (name, plain.status_code) == ("problem", 422)
    for key in ("error_code", "detail", "recovery_patches"):
        assert document.get(key) == plain.json().get(key)


async def test_budget_curve_passes_through_the_plan(client):
    _, r = await make_plan(client)
    plan = r.json()
    curve = (await client.get(f"{API}/plans/{plan['plan_id']}/budget-curve")).json()
    points = {p["budget_inr"]: p for p in curve["points"]}
    assert list(points) == sorted(points)
    assert points[1_000_000]["expected_views"] == plan["summary"]["expected_views"]
    for p in curve["points"]:
        assert not p["feasible"] or p["total_spend_inr"] <= p["budget_inr"]
    # What the curve promises is what a revision delivers.
    r = await client.post(
        f"{API}/plans/{plan['plan_id']}/revise", json={"patch": {"budget_inr": 1_500_000}}
    )
    assert r.json()["summary"]["expected_views"] == points[1_500_000]["expected_views"]


async def test_newest_creator_limit_wins_over_an_older_one(client):
    _, r = await make_plan(client)
    url = f"{API}/plans/{r.json()['plan_id']}/revise"
    few = await client.post(url, json={"revision_prompt": "at most 3 creators"})
    assert few.status_code == 200, few.text
    assert few.json()["summary"]["creators_selected"] <= 3
    url = f"{API}/plans/{few.json()['plan_id']}/revise"
    more = await client.post(url, json={"revision_prompt": "at least 5 creators"})
    assert more.status_code == 200, more.text
    assert more.json()["summary"]["creators_selected"] >= 5


async def test_real_and_demo_creators_are_not_mixed_up_when_reporting_ready(client):
    with Session(sync_engine()) as s, s.begin():
        s.execute(update(Creator).values(is_simulated=False))
    try:
        r = await client.get("/ready")
        assert r.status_code == 503
        assert "INTEL_ADAPTER=local" in r.json()["detail"]
    finally:
        with Session(sync_engine()) as s, s.begin():
            s.execute(update(Creator).values(is_simulated=True))


async def test_plans_report_the_limits_they_were_solved_under(client):
    _, r = await make_plan(client)
    plan = r.json()
    assert plan["limits"]["min_brand_fit"] == 0.7
    child = plan
    for patch in ({"min_brand_fit": 0.6}, {"max_creators": 7}):
        r = await client.post(f"{API}/plans/{child['plan_id']}/revise", json={"patch": patch})
        child = r.json()
    # Changes add up across versions.
    assert (child["limits"]["min_brand_fit"], child["limits"]["max_creators"]) == (0.6, 7)
    assert all(a["audit_evidence"]["brand_fit"] >= 0.6 for a in child["allocations"])


@pytest.mark.parametrize("budget", ["10 lakh", "6 lakh"])
@pytest.mark.parametrize(
    ("product", "kind"),
    [
        ("interior design service for middle class homes", "home_interior"),
        ("filter coffee powder", "food_beverage"),
        ("cotton saree collection", "fashion_apparel"),
        ("hotel booking app for family trips", "travel_tourism"),
        ("mutual fund SIP app", "personal_finance"),
        ("baby diapers", "parenting_family"),
        ("beard trimmer", "mens_grooming"),
        ("protein powder for gym beginners", "fitness_wellness"),
        ("wireless earbuds", "tech_gadgets"),
        ("stand-up comedy show tickets", "comedy_entertainment"),
    ],
)
async def test_demo_creators_match_the_product(client, product, kind, budget):
    _, r = await make_plan(client, f"Launching a {product} in India. Budget {budget} rupees.")
    assert r.status_code == 200, r.text
    kinds = {c.creator_id: c.category for c in MOCK_CREATORS}
    assert {kinds[a["creator_id"]] for a in r.json()["allocations"]} == {kind}
