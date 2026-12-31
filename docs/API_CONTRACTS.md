# API Contracts & Integration DTOs (`/api/v1`)

> **Day-2 Contract Freeze**: Member 2 freezes all Pydantic v2 schemas in `backend/app/schemas/` and exports `docs/openapi.json` via `make export-openapi`. Member 3 then runs `make gen-client` (`openapi-typescript`) to generate `frontend/src/api/generated/schema.d.ts`, and Member 1 builds directly against Contract A.

Write endpoints accept an optional `X-Demo-Workspace-Key` header in deployed environments to prevent unauthorized quota drain while keeping judge demos frictionless.

---

## 1. Ten-Operation Endpoint Registry

| # | Operation | Method & Path | Owner | Purpose |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Parse & Create Campaign | `POST /api/v1/campaigns/parse` | M2 | Parse NL brief → `CampaignSpec` + selective follow-ups; persist campaign |
| 2 | Retrieve Campaign Spec | `GET /api/v1/campaigns/{campaign_id}` | M2 | Fetch stored spec, raw brief, inferred defaults & linked plan IDs |
| 3 | Get Topic Trends | `GET /api/v1/trends?category=&horizon_weeks=4&as_of=` | M2 | Return Damped Holt forecasts, 80% PIs, direction, confidence & `M_trend` |
| 4 | Obtain Influencer Predictions | `POST /api/v1/agents/intel/predict` | M1 (port in M2) | Batch LightGBM + MAPIE CQR `[low, med, high]` predictions |
| 5 | Retrieve Audit Assessments | `POST /api/v1/agents/auditor/assess` | M3 (port in M2) | Batch reliability, anomaly indicators, brand fit & non-accusatory evidence |
| 6 | Generate Optimized Plan | `POST /api/v1/campaigns/{campaign_id}/plans` | M2 | Fan out to 3 agents + solve HiGHS MILP + persist run + generate narrative |
| 7 | Retrieve Campaign Plan | `GET /api/v1/plans/{plan_id}` | M2 | Fetch persisted plan summary, allocations, exclusions, evidence & narrative |
| 8 | Explain Inclusion/Exclusion | `GET /api/v1/plans/{plan_id}/explain/{creator_id}` | M2 | Return deterministic evidence + live counterfactual swap MILP |
| 9 | Revise Plan (What-If) | `POST /api/v1/plans/{plan_id}/revise` | M2 | Re-solve under new budget (e.g., ₹6L), objective, or overrides; return diff vs. parent |
| 9a | Budget Curve | `GET /api/v1/plans/{plan_id}/budget-curve` | M2 | Best plan at several budgets, for the budget slider |
| 6a | Generate With Progress | `POST /api/v1/campaigns/{campaign_id}/plans/stream` | M2 | Same as 6, but streams `stage` events (SSE), then `done {plan_id}` or `problem` |
| 10 | Compare with Baseline | `POST /api/v1/evaluations/baseline-compare` | M2 | Compare active plan (or Check 4 cutoff) vs. Top-Followed baseline at identical budget |

> `docs/openapi.json` is the exact contract; the JSON below is illustrative. Additions for the UI: `ParseRequest.clarifications` (answers to follow-ups), `allocations[].slot_evidence`, `exclusions[].agent_disagreement`, `provenance_flags.relaxed_defaults`, `counterfactual_if_removed`, `objective_mode`, `limits` and `changes` on plans (what a revision was understood to ask for), and `recovery_patches[]` on 422 responses. Each recovery patch has been re-solved and can be sent back unchanged as `override_constraints` or `patch`.

Plus infrastructure probes: `GET /health` and `GET /ready`.

---

## 2. Core JSON Examples

### Operation 1 — `POST /api/v1/campaigns/parse` (Response `201`)

```json
{
  "campaign_id": "cmp_01JG4X8K9V2R7M",
  "parser_source": "gemini-helium",
  "parser_latency_ms": 1140,
  "status": "ready_to_optimize",
  "raw_brief": "We are launching a premium sunscreen for college students in India. We have ₹10 lakh and want to maximize engagement and reach among young consumers over the next month. Avoid creators with suspicious engagement.",
  "campaign_spec": {
    "brand_positioning": "premium_d2c",
    "product_category": "beauty_skincare",
    "product_keywords": ["sunscreen", "spf", "uv protection", "skincare", "gel sunscreen"],
    "target_audience": {
      "age_band": "18-24",
      "persona": "college_students",
      "geo_country": "IN",
      "geo_tiers": ["metro", "tier_1", "tier_2"]
    },
    "budget_inr": 1000000,
    "campaign_duration_weeks": 4,
    "platforms": ["youtube"],
    "objective": {
      "mode": "balanced",
      "weight_reach": 0.50,
      "weight_engagement": 0.50,
      "risk_aversion_lambda": 0.35
    },
    "constraints": {
      "min_brand_fit": 0.70,
      "min_reliability": 0.75,
      "avoid_high_anomaly": true,
      "max_single_creator_budget_share": 0.35,
      "min_creators": 4,
      "max_creators": 10,
      "max_posts_per_creator": 3,
      "min_rising_topic_budget_share": 0.60,
      "force_include_creator_ids": [],
      "force_exclude_creator_ids": []
    }
  },
  "inferred_defaults": [
    {
      "field": "platforms",
      "value": ["youtube"],
      "reason": "No platform specified; defaulted to YouTube where real-post ML predictions are active."
    },
    {
      "field": "constraints.max_single_creator_budget_share",
      "value": 0.35,
      "reason": "Default portfolio diversification cap prevents over-concentrating ₹10,00,000 in one creator."
    }
  ],
  "follow_up_questions": []
}
```

### Operation 6 — `POST /api/v1/campaigns/{campaign_id}/plans`

Request:
```json
{
  "override_constraints": null,
  "include_narrative": true,
  "pricing_regime": "india_2026_midmarket"
}
```

Response (`200 OK`):
```json
{
  "plan_id": "pln_01JG4Y2A8C91K",
  "campaign_id": "cmp_01JG4X8K9V2R7M",
  "version": 1,
  "parent_plan_id": null,
  "status": "optimal",
  "solver_metadata": {
    "solver": "scipy_highs",
    "solve_time_ms": 11.4,
    "mip_gap": 0.0,
    "utopia_views_eff": 1713056.0,
    "utopia_eng_eff": 109536.0,
    "pareto_reach_pct": 93.89,
    "pareto_engagement_pct": 100.0
  },
  "provenance_flags": {
    "predictions_source": "lightgbm_cqr_v1.2",
    "pricing_is_simulated": true,
    "pricing_regime": "india_2026_midmarket",
    "degraded_agents": []
  },
  "summary": {
    "budget_inr": 1000000,
    "total_spend_inr": 997850,
    "unspent_inr": 2150,
    "budget_utilization_pct": 99.78,
    "creators_selected": 7,
    "total_posts": 13,
    "expected_views": { "low": 1274040, "median": 1689560, "high": 2207720 },
    "expected_engagement": { "low": 83288, "median": 116532, "high": 157920 },
    "estimated_cpm_inr": 590.6,
    "estimated_cpe_inr": 8.56
  },
  "allocations": [
    {
      "creator_id": "cr_in_005",
      "display_alias": "Dermatology Educator",
      "tier": "mid_tier",
      "posts_allocated": 2,
      "allocated_spend_inr": 313500,
      "budget_share_pct": 31.35,
      "predicted_views": { "low": 369800, "median": 473000, "high": 593400 },
      "predicted_engagement": { "low": 22704, "median": 31304, "high": 41280 },
      "trend_evidence": {
        "topic_slug": "spf_pa_testing",
        "direction": "rising",
        "forecast_growth_pct": 26.0,
        "confidence": 0.88,
        "multiplier": 1.229
      },
      "audit_evidence": {
        "brand_fit": 0.96,
        "reliability": 0.97,
        "anomaly_severity": "low",
        "warnings": []
      },
      "deterministic_rationale": "Selected for 2 posts (₹3,13,500) based on highest brand fit (0.96), reliability (0.97), and rising 'spf_pa_testing' demand (+26.0%, M=1.229). A 3rd post was skipped because marginal utility/₹1L fell from 0.1035 to 0.0584 and would exceed the 35% spend cap."
    }
  ],
  "exclusions": [
    {
      "creator_id": "cr_in_006",
      "display_alias": "Viral Beauty Macro (Flag)",
      "exclusion_type": "guardrail",
      "reason_codes": ["HIGH_ANOMALY_FLAG", "RELIABILITY_BELOW_MIN"],
      "detail": "Flagged for human review by Campaign Auditor (reliability 0.42 < minimum 0.75; unusual comment-to-like and view dispersion)."
    },
    {
      "creator_id": "cr_in_007",
      "display_alias": "Campus Comedy Macro",
      "exclusion_type": "economic_tradeoff",
      "reason_codes": ["LOWER_MARGINAL_UTILITY_PER_INR"],
      "detail": "Eligible, but slot-1 balanced utility per ₹1L (0.0783) ranked below selected skincare creators."
    }
  ],
  "narrative": {
    "narrator_model": "gemini-helium",
    "grounding_verified": true,
    "executive_summary": "Allocated ₹9,97,850 (99.78% of budget) across 7 vetted creators and 13 posts, projecting 1.27M–2.21M views (1.69M median) and 83.3K–157.9K engagements (116.5K median)."
  }
}
```

### Operation 8 — `GET /api/v1/plans/{plan_id}/explain/cr_in_007`

```json
{
  "plan_id": "pln_01JG4Y2A8C91K",
  "creator_id": "cr_in_007",
  "selected": false,
  "exclusion_type": "economic_tradeoff",
  "counterfactual_if_forced": {
    "feasible": true,
    "required_spend_inr": 220000,
    "displaced_creators": ["cr_in_004", "cr_in_011"],
    "post_reductions": { "cr_in_002": { "from": 2, "to": 1 } },
    "median_views_delta": 174200,
    "median_engagement_delta": -8432,
    "new_cpm_inr": 535.5,
    "new_cpe_inr": 9.23,
    "summary": "Forcing CR-07 into the ₹10,00,000 plan adds +174,200 median views (lowering CPM to ₹535.50) but sacrifices -8,432 engagements (raising CPE to ₹9.23) by displacing CR-04, CR-11, and CR-02's 2nd post."
  }
}
```

### Operation 9 — `POST /api/v1/plans/{plan_id}/revise` (Live ₹6L Adaptation)

Request:
```json
{
  "revision_prompt": "Reduce the budget to ₹6 lakh and keep suspicious creator filters active.",
  "patch": {
    "budget_inr": 600000,
    "min_creators": 3,
    "force_include_creator_ids": [],
    "force_exclude_creator_ids": [],
    "objective_mode": null,
    "override_guardrails": false
  }
}
```

Returns child `plan_id` (`version: 2`, `parent_plan_id: "pln_01JG4Y2A8C91K"`) with `total_spend_inr: 597750`, `creators_selected: 6`, `total_posts: 8`, and deterministic `delta_vs_parent`:
`spend_delta_inr: -400100`, `views_median_delta: -609560`, `eng_median_delta: -40912`, `creators_dropped: ["cr_in_011"]`, `post_count_changes: {"cr_in_005": [2, 1], "cr_in_003": [2, 1], "cr_in_002": [2, 1], "cr_in_009": [2, 1]}`.

---

## 3. Contract A — Influencer Intel (Member 1 → Member 2)

`POST /api/v1/agents/intel/predict`

| Field | Type | Req | Validation & Usage |
| :--- | :--- | :-: | :--- |
| `creator_id` | `str` | Yes | Matches `creators.creator_id` |
| `pred_views_low/med/high` | `float` | Yes | `0 <= low <= med <= high` (80% CQR interval: P10/P50/P90) |
| `pred_eng_low/med/high` | `float` | Yes | `0 <= low <= med <= high` and `pred_eng_med <= pred_views_med` |
| `uncertainty_score` | `float` | Yes | `(high - low) / max(med, 1)` in `[0, 10]` |
| `model_version` | `str` | Yes | Semantic tag (e.g., `"lgbm_cqr_v1.2"`) |
| `feature_cutoff_at` | `datetime (UTC)` | Yes | Enforces zero look-ahead in Check 4 |
| `top_feature_drivers` | `list[str]` | Opt | Top 2–3 SHAP/feature drivers fed into Evidence Builder |
| `sample_posts_used` | `int` | Opt | `<5` triggers cold-start caution badge |

---

## 4. Contract B — Campaign Auditor (Member 3 → Member 2)

`POST /api/v1/agents/auditor/assess`

| Field | Type | Req | Validation & Usage |
| :--- | :--- | :-: | :--- |
| `creator_id` | `str` | Yes | Matches `creators.creator_id` |
| `reliability_score` | `float` | Yes | Bounded `[0.0, 1.0]`; used in guardrail (`r_i >= r_min`) & multiplier |
| `anomaly_severity` | `"low" \| "medium" \| "high"` | Yes | `"high"` hard-excludes when `avoid_high_anomaly=true` |
| `brand_fit_score` | `float` | Yes | Bounded `[0.0, 1.0]`; used in guardrail (`f_i >= f_min`) & multiplier |
| `safety_pass` | `bool` | Yes | `false` hard-excludes regardless of budget or score |
| `anomaly_indicators` | `list[dict]` | Yes | Structured peer-tier z-scores (`metric`, `observed`, `tier_median`, `z_score`) |
| `evidence` | `list[str]` | Yes | **Non-accusatory** factual bullets for Evidence Trace & UI |
| `warnings` | `list[str]` | Opt | Actionable review notices for brand manager |
| `confidence` / `limitations` | `float` / `str` | Opt | Explicit public-API observability caveats |

Example response:
```json
{
  "auditor_version": "audit_iforest_minilm_v1.0",
  "assessments": [
    {
      "creator_id": "cr_in_006",
      "reliability_score": 0.42,
      "anomaly_severity": "high",
      "brand_fit_score": 0.84,
      "safety_pass": true,
      "anomaly_indicators": [
        { "metric": "comment_to_like_ratio", "observed": 0.0018, "tier_median": 0.019, "z_score": -3.1 },
        { "metric": "view_spike_cv", "observed": 2.45, "tier_median": 0.68, "z_score": 3.4 }
      ],
      "evidence": [
        "Recent beauty haul titles align semantically with skincare brief (cosine similarity 0.84).",
        "Comment-to-like ratio (0.18%) lies well below macro peer median (1.9%) with elevated view dispersion (CV 2.45); manual review recommended prior to contracting."
      ],
      "warnings": ["Elevated statistical engagement anomaly indicator — excluded under active reliability guardrail."],
      "confidence": 0.81,
      "limitations": "Derived solely from public post counts; does not constitute proof of inauthentic activity."
    }
  ]
}
```

---

## 5. Failure Handling Matrix (RFC 7807 `application/problem+json`)

| Failure Condition | HTTP Status | `error_code` | Recovery Behavior |
| :--- | :---: | :--- | :--- |
| Agent unavailable or >5 s timeout | `200` (degraded) / `503` | `AGENT_DEGRADED` | Serve latest cached DB predictions/audits with `degraded_agents` warning |
| Invalid ML/Auditor output (`low > high`, NaN, out of `[0,1]`) | `200` (row dropped) / `502` | `INVALID_AGENT_PAYLOAD` | Drop corrupted row, log alert, continue if pool ≥ `min_creators` |
| Missing topic trend history | `200` (neutral) | `TREND_COLD_START` | `direction="stable"`, `confidence=0.15`, `multiplier=1.00` |
| Too few eligible creators | `422` | `INSUFFICIENT_ELIGIBLE_CREATORS` | Return exact counts pruned per guardrail + option to lower `min_creators` |
| MILP infeasible | `422` | `OPTIMIZATION_INFEASIBLE` | Run Phase-1 Elastic Relaxation; return slack diagnosis + 3 clickable patches |
| Follow-up not answered | `409` | `CAMPAIGN_NEEDS_CLARIFICATION` | Re-post the brief with `clarifications` |
| Forced creator is flagged | `422` | `GUARDRAIL_OVERRIDE_REQUIRED` / `SAFETY_GATE_NOT_OVERRIDABLE` | Confirm with `override_guardrails: true` (never possible for safety) |
| Plan evidence past 30 days | `410` | `EVIDENCE_EXPIRED` | Generate a new plan |
| Mid-planning budget change | `200` | — | Create immutable child `plan_revision` reusing cached agent snapshots |

---

## 6. Day-2 Mock Adapters

Controlled via `.env` flags so all three teammates work in parallel without waiting:
- `INTEL_ADAPTER=mock|local|http`
- `AUDITOR_ADAPTER=mock|local|http`

Mock fixtures cover **30 pseudonymous Indian creators across 6 verticals** (including all 12 worked-example profiles from [MATHEMATICAL_SPECS.md](MATHEMATICAL_SPECS.md)).
