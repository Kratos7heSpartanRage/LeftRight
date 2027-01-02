# System Architecture — LeftRight

**LeftRight** is engineered as a **Modular Monolith** with strict hexagonal (Ports & Adapters) boundaries and a **one-way numerical firewall** around every LLM call.

---

## 1. Architectural Pattern Decision

| Pattern | Advantages | Risks (3 Engineers, 15 Days) | Decision |
| :--- | :--- | :--- | :--- |
| **Modular Monolith** (single FastAPI process, typed `Protocol` agent ports) | One container to deploy, ACID DB transactions across agents, zero inter-service network serialization bugs, sub-second debugging, simple `docker compose up` | Needs disciplined package boundaries & `CODEOWNERS` reviews | **PRIMARY** |
| **Separate Microservices** (4 HTTP servers) | Independent scaling, polyglot runtimes | 4 Dockerfiles, 4 cold starts, cascading HTTP 502s during live demos, heavy ops overhead | Rejected |
| **Hybrid** (monolith + optional HTTP adapter toggle) | Member 1 can deploy LightGBM as an in-process module OR standalone HTTP service behind `InfluencerIntelPort` | Minimal (~60 lines) adapter code | **Supported** (default: in-process) |

**Explicitly excluded:** Kafka, Kubernetes, Celery, Redis, LangChain/LangGraph. A full campaign plan evaluates 50–300 creators, runs LightGBM in ~20–50 ms, solves HiGHS MILP in ~5–20 ms, and executes 1–2 LLM calls (1–3 s) — all comfortably inside one async HTTP request. Batch ETL runs as standalone Python CLI scripts via `uv run`.

---

## 2. Technology Stack

| Layer | Choice | Rationale |
| :--- | :--- | :--- |
| **Language & Pkg Mgr** | Python 3.12 + `uv` (`uv.lock`) | Broad prebuilt wheel coverage (`lightgbm`, `statsmodels`, `highspy`) and reproducible lockfiles across 3 laptops |
| **Backend API** | FastAPI `0.168.5` + Uvicorn + Pydantic v2 (`2.12+`) | Auto-generates OpenAPI 3.1 (`/openapi.json`) for TypeScript client generation; strict schema validation |
| **Database & ORM** | PostgreSQL 16+ (Neon Free) + SQLAlchemy `2.1.10` (`asyncpg`) + Alembic (`psycopg3`) | Permanent 1 GB free tier, no 7-day pause (Supabase) or 30-day expiry (Render); enable `pool_pre_ping=True` for scale-to-zero wake-up |
| **MILP Solver** | `scipy.optimize.milp` (HiGHS engine) | MIT-licensed, embedded in SciPy, leads open-source benchmarks, avoids PuLP 4.x breaking changes |
| **Trend Forecasting** | `statsmodels` (Damped Holt + residual bootstrap) | Fast (<5 ms/topic), conservative damping, avoids Prophet/CmdStan build overhead |
| **ML Prediction (M1)** | LightGBM + MAPIE (Conformalized Quantile Regression) | Fast CPU inference (<50 ms), calibrated `[P10, P50, P90]` 80% intervals |
| **Audit & Brand Fit (M3)** | `scikit-learn` (`IsolationForest`) + `sentence-transformers` (MiniLM offline embeddings) | Unsupervised, non-accusatory outlier flags; pre-compute embeddings offline so runtime container omits PyTorch |
| **Runtime LLMs** | `google-genai` (`gemini-helium`, fallback: `claude-sonnet-5-6` / deterministic regex) | Native structured JSON output; strict schema + regex numeric firewall (note: free tier outside EEA/UK/CH trains on prompts — **never send PII**) |
| **Frontend (M3)** | React 19 + TypeScript 5.9 + Vite 7 + Tailwind CSS v4 + TanStack Query + shadcn/ui | Fast typed SPA with OpenAPI-generated API client, crisp analytical cards & interactive budget/pushback controls |
| **Hosting** | One container serving the website and API on Google Cloud Run + Neon Free (DB) | One address, no CORS setup. Simulated mode uses 163 MB; real-creator mode uses about 910 MB, so give it 2 GiB. Smaller free alternative for simulated mode: `render.yaml` |
| **Observability** | `structlog` JSON logs + Request-ID middleware + `/health` & `/ready` | Lightweight, native Cloud Run log viewer ingestion |

---

## 3. System & Deployment Diagram

```mermaid
flowchart TB
    subgraph Client["Frontend Layer — Member 3 (served by the same container)"]
        UI["React 19 + Vite 7 + Tailwind v4 SPA\n(Brief Input, Agent Convergence, Budget Slider, Pushback Drawer)"]
    end

    subgraph Backend["FastAPI Modular Monolith — Member 2 (Cloud Run / Docker)"]
        API["FastAPI REST API (/api/v1/*)\nPydantic v2 Validation + OpenAPI 3.1"]
        ORCH["Campaign Orchestrator\n(Timeouts, Retries, Atomic TX)"]
        GP["Goal Parser (M2)\n(Gemini Helium JSON + INR Regex Fallback)"]
        TS["Trend Scout (M2)\n(statsmodels Damped Holt + Bootstrap PI)"]
        OPT["MILP Budget Optimizer (M2)\n(scipy.optimize.milp / HiGHS + Elastic Relaxation)"]
        EXP["Deterministic Evidence Builder (M2)\n(Marginal Utility, Binding Constraints, Counterfactuals)"]
        NAR["Grounded Narrator (M3)\n(LLM restricted strictly to Evidence JSON + Regex Verifier)"]

        subgraph Adapters["Typed Agent Ports (mock | local | http)"]
            INTEL["Influencer Intel Adapter (M1)\nLightGBM Quantile + MAPIE CQR"]
            AUD["Campaign Auditor Adapter (M3)\nIsolation Forest + MiniLM Brand Fit"]
        end
    end

    subgraph Data["Persistence & Offline ETL — Member 1 & Member 2"]
        PG[("PostgreSQL 16+ (Neon Free)\n13 Normalized Tables + 30-Day YT TTL")]
        ETL["Batch ETL Pipelines (uv CLI)\nYouNiverse v1.1 | YouTube Data API v3\nWikimedia Pageviews | Google Trends IN CSV"]
    end

    UI <-->|"HTTPS JSON (Generated TS Client)"| API
    API --> ORCH
    ORCH --> GP
    ORCH --> TS
    ORCH --> INTEL
    ORCH --> AUD
    ORCH --> OPT
    OPT --> EXP
    EXP --> NAR
    ORCH <-->|"SQLAlchemy 2.1 Async"| PG
    TS <--> PG
    ETL -->|"Idempotent Upsert"| PG
```

---

## 4. End-to-End Sequence Diagram (Plan & ₹10L → ₹6L Pushback)

```mermaid
sequenceDiagram
    autonumber
    actor BM as Brand Manager
    participant FE as React AI-Native UI (M3)
    participant API as FastAPI Orchestrator (M2)
    participant GP as Goal Parser (M2)
    participant TS as Trend Scout (M2)
    participant II as Influencer Intel (M1)
    participant CA as Campaign Auditor (M3)
    participant MILP as HiGHS Optimizer (M2)
    participant NAR as Grounded Narrator (M3)
    participant DB as PostgreSQL (Neon)

    BM->>FE: Enter brief ("Premium sunscreen for college students in India, ₹10 lakh...")
    FE->>API: POST /api/v1/campaigns/parse
    API->>GP: Parse brief (Gemini Helium + Pydantic v2 + INR Normalizer)
    GP-->>API: CampaignSpec (budget=1000000, follow_ups=[])
    API->>DB: Persist campaign + campaign_spec
    API-->>FE: 201 Created (CampaignSpec + inferred_defaults)

    BM->>FE: Confirm & Generate Plan
    FE->>API: POST /api/v1/campaigns/{id}/plans
    par Parallel Agent Evidence Gathering
        API->>TS: Forecast relevant topics (horizon=4w)
        TS-->>API: TopicTrendForecast[] (g_hat, 80% PI, confidence, M_trend)
    and
        API->>II: Predict creator post views & engagement intervals
        II-->>API: CreatorPrediction[] (low, median, high, model_version)
    and
        API->>CA: Audit creator reliability & brand-fit alignment
        CA-->>API: CreatorAudit[] (reliability, anomaly_severity, brand_fit, evidence)
    end

    API->>MILP: Solve Utopia (V*, E*) + Normalized MILP + Evidence Trace
    MILP-->>API: Optimal Plan (₹9,97,850, 7 creators, 13 posts)
    API->>DB: Persist optimization_run + selected_allocations (Atomic TX)
    API->>NAR: Narrate strictly from serialized Evidence Trace JSON
    NAR-->>API: Grounded Executive Brief + Creator Explanations
    API-->>FE: 200 OK (Plan + Evidence + Narrative)

    Note over BM,FE: Live Pushback & Budget Adaptation Flow
    BM->>FE: "Why exclude CR-07? Also reduce budget to ₹6 lakh."
    FE->>API: POST /api/v1/plans/{plan_id}/revise (budget=600000)
    API->>DB: Reload cached predictions, audits & trends (zero redundant ML calls)
    API->>MILP: Re-solve MILP at ₹6,00,000 + compute delta vs Plan v1
    MILP-->>API: Revised Plan v2 (₹5,97,750, 6 creators, 8 posts)
    API->>DB: Persist child optimization_run + plan_revision
    API->>NAR: Narrate exact diff & trade-off
    API-->>FE: 200 OK (Plan v2 + Delta Comparison)
```

---

## 5. Data-Flow Diagram: One-Way Numerical Firewall

The defining invariant of LeftRight is that **LLMs never sit inside the numerical path**:

```mermaid
flowchart LR
    BRIEF["Natural-Language Brief"] --> GP["Goal Parser\n(LLM Semantics + INR Regex Override)"]
    GP -->|"Typed CampaignSpec\n(Budget, Objective, Guardrails)"| JOIN["Candidate Matrix Builder"]

    HIST["Historical Posts &\nCausal Lag Features"] --> II["Influencer Intel (M1)"]
    II -->|"Views & Eng [P10, P50, P90]"| JOIN

    WIKI["Wikimedia + Google Trends IN\n+ YouTube Topic Velocity"] --> TS["Trend Scout (M2)"]
    TS -->|"g_hat, Confidence,\nM_trend in [0.75, 1.35]"| JOIN

    TEXT["Creator Bio, Captions &\nEngagement Ratios"] --> CA["Campaign Auditor (M3)"]
    CA -->|"Brand Fit [0,1],\nReliability [0,1], Flags"| JOIN

    COST["Pricing Engine\n(2026 India Rate-Card Model)"] --> JOIN

    JOIN -->|"Validated Numeric Matrix\n(Zero LLM Tokens)"| MILP["HiGHS MILP Solver"]
    MILP -->|"z_{i,k}*, Slack Diagnostics,\nCounterfactuals"| EV["Deterministic Evidence JSON"]
    EV -->|"Read-Only Grounding Input"| NAR["Grounded LLM Narrator\n(+ Post-Gen Regex Verifier)"]
    EV --> UI["Frontend KPIs, Charts & Tables\n(Rendered Directly from Math)"]
    NAR --> UI
```

---

## 6. How Agent Disagreements Are Settled (Core Challenge Requirement)

The official EnCode 2027 PDF explicitly highlights: *"A creator may be riding a fast-growing topic while their numbers look suspicious. How your system settles that, and how it tells the manager, is a central part of the challenge."*

Our deterministic precedence hierarchy resolves conflicts transparently:

1. **Hard Safety & Reliability Gates Win First**: If Campaign Auditor sets `safety_pass = false`, OR `brand_fit < f_min` (default `0.70`), OR `reliability < r_min` (default `0.75`), OR (`avoid_high_anomaly = true` AND `anomaly_severity = "high"`), the MILP fixes `ub(z_{i,k}) = 0` — **high predicted views or hot trend momentum can never silently override a risk flag**.
2. **Continuous Multiplicative Trade-Offs Inside Eligible Pool**: Among eligible creators, Trend Scout (`M_trend ∈ [0.75, 1.35]`), Brand Fit (`f_i`), Reliability (`r_i`), and downside risk-adjusted predictions (`V^risk, E^risk`) multiply together so weak confidence or moderate friction naturally shrinks allocation without dropping strong specialists blindly.
3. **Explicit Human Override With Warning**: Managers can force-include a filtered creator by explicitly passing `override_guardrails=true`. The brand-safety gate (`safety_pass = false`) is the one exception and cannot be overridden. The UI renders a visible risk badge and exact counterfactual trade-off so the human always owns the final call.
4. **What Counts as a Disagreement**: A creator who fits the product, was held back by the Auditor for risk, and was wanted by another agent: Trend Scout calls their topic rising, or Influencer Intel forecasts at least as many views per rupee as the median chosen creator. `exclusions[].supported_by` names those agents. The UI also lists chosen creators whose topic is declining, where Trend Scout was outweighed.
5. **One Unified Explanation**: Rather than showing three disconnected reports, the UI surfaces a single decision card per creator showing *how all three agents contributed* and *which rule decided inclusion or exclusion*.

---

## 7. Error-Handling & Graceful Degradation

| Failure Mode | Strategy |
| :--- | :--- |
| **LLM timeout (>8 s) / HTTP 429 / `schema_enforcement_failed`** | Max 2 jittered retries, then automatic switch to `DeterministicGoalParser` (`parser_source="deterministic_fallback"`) or structured template narrator |
| **Agent timeout (>5 s) or crash** | `asyncio.wait_for(..., timeout=5.0)`; Intel falls back to latest cached `prediction_records` with `degraded_agents` warning; Auditor uses conservative dispersion heuristic with warning |
| **Invalid agent payload** | Pydantic guard rejects NaNs, negatives, or inverted intervals (`low > med > high`) before entering the solver |
| **MILP infeasible constraints** | Never returns HTTP 500; runs Phase-1 Elastic Relaxation (<10 ms) and returns HTTP 422 with exact slack diagnosis + clickable recovery patches |
| **Neon Free cold start (5-min idle)** | SQLAlchemy configured with `pool_pre_ping=True`, `pool_size=5`, `max_overflow=5`, 10 s connect timeout |

---

## 8. Prototype vs. Commercial SaaS Boundary

| Area | EnCode 2027 Prototype | Commercial SaaS (Post-Hackathon) |
| :--- | :--- | :--- |
| **Auth & Multi-Tenancy** | Single demo workspace + optional `X-Demo-Workspace-Key` header; zero user PII | OIDC/OAuth2 SSO, Postgres RLS per brand tenant, RBAC approvals |
| **Data & Legal** | Official YouTube API v3, CC BY 4.0 YouNiverse, CC0 Wikimedia, attributed Trends CSV, 30-day TTL purge | Meta App Review (`business_discovery` + consented Insights OAuth), YouTube quota extension, DPDP/GDPR sign-off |
| **Pricing & Ops** | Simulated 2026 Indian rate curves (3 regimes) | Live creator quote CRM, usage-rights/whitelisting add-ons, GST & Sec 194R TDS |
| **MLOps & HA** | Versioned `.joblib` artifacts, reproducible eval JSONs, `structlog`, Cloud Run 1 GiB + Neon Free | Weekly drift alerts, automated retraining, Prometheus/Grafana, multi-replica always-on HA |
