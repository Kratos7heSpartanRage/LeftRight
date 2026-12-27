# Member 2 Guide — Trend Scout, Core Backend, Goal Parser, HiGHS MILP & Check 4

> **Quick Summary**: You own the **FastAPI modular monolith**, **PostgreSQL 16+ schema (13 tables)**, **Goal Parser**, **Agent 2 (Trend Scout)**, **Pricing Engine**, **HiGHS MILP Optimizer + Evidence/Counterfactual Engine**, **Validation Check 4**, and **CI/Reproducibility/Cloud Run deployment**. *(Note: Member 3 bootstrapped the initial repo skeleton for everyone to fork; you lead ongoing backend, CI, and reproducibility.)*

---

## 1. Your Ownership & Directories

- `backend/` — FastAPI app, `core/`, `api/v1/`, `schemas/`, `models/`, `repositories/`, `services/`, `adapters/`, `alembic/`, `tests/`, `Dockerfile`, `pyproject.toml`, `uv.lock`
- `pipelines/etl/wikimedia_trends.py` & `pipelines/etl/gtrends_csv_load.py`
- `pipelines/compliance/purge_expired_youtube.py`
- `evaluation/` (Validation Check 4 JSON & scripts; shared with M1)
- `.github/workflows/ci.yml`, `Makefile`, `docker-compose.yml` (ongoing maintenance)

---

## 2. Core Modules You Build

| Module | Path | Key Responsibility |
| :--- | :--- | :--- |
| **Core Config & DB** | `backend/app/core/` | `pydantic-settings`, async SQLAlchemy pool (`pool_pre_ping=True`), RFC 7807 error handlers, `structlog` request IDs, optional `X-Demo-Workspace-Key` |
| **Frozen Schemas** | `backend/app/schemas/` | Shared Pydantic v2 DTOs (`campaign`, `trend`, `intel`, `auditor`, `plan`, `evaluation`) → `make export-openapi` → `docs/openapi.json` |
| **Agent Ports & Mocks** | `backend/app/adapters/` | Typed `Protocol` ports + Day-2 mock fixtures (30 pseudonymous Indian creators incl. 12 worked-example profiles); toggled via `INTEL_ADAPTER` / `AUDITOR_ADAPTER` |
| **Goal Parser** | `backend/app/services/goal_parser/` | `gemini-helium` structured JSON + Indian currency regex override + XML `<campaign_brief>` isolation + input gate (`422`) + ≤2 selective follow-ups + `DeterministicGoalParser` fallback |
| **Trend Scout** | `backend/app/services/trend_scout/` | Strict `week_start <= as_of_date` slicing; availability-weighted composite index (50% Trends CSV, 30% YT velocity, 20% Wikimedia CC0); `statsmodels` Damped Holt + 1,000-draw bootstrap 80% PI; `M_trend ∈ [0.75, 1.35]`; EMA fallback (`<12` wks) |
| **Pricing Engine** | `backend/app/services/pricing/rate_card.py` | 2026 Indian simulated pricing Regimes A/B/C with monotonic bundle discounts `[1.00, 0.90, 0.85]` & `is_simulated=True` |
| **HiGHS MILP Optimizer** | `backend/app/services/optimizer/` | Named `ConstraintBuilder`, `scipy.optimize.milp` (binary slots `0–3`, diminishing returns `[1.00, 0.72, 0.48]`, downside risk `λ`, 2-phase Utopia normalization, 8 constraints), Phase-1 elastic relaxation (`<10 ms`), Evidence Builder & counterfactual swaps |
| **Orchestrator** | `backend/app/services/orchestrator/planner.py` | Parallel fan-out (`timeout=5.0`), cache degradation w/ `degraded_agents`, atomic commits, cached reuse for instant `<200 ms` `/revise` |
| **Validation Check 4** | `backend/app/services/evaluation/backtest.py` | Rolling-origin YouNiverse backtest: 4 quarterly cutoffs × `₹10L` & `₹6L` × Regimes A/B/C vs. Top-Followed baseline + 1,000-resample paired bootstrap 95% CIs |

Full equations and worked examples are in [MATHEMATICAL_SPECS.md](MATHEMATICAL_SPECS.md). DB tables, indexes & CHECK constraints are in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md). API contracts are in [API_CONTRACTS.md](API_CONTRACTS.md).

---

## 3. Your First 48 Hours & Key Milestones

- **Hours 0–4**: Fork repo, provision Neon Free Postgres, initialize `backend/pyproject.toml` + `uv.lock` + `Dockerfile`.
- **Hours 4–12**: Freeze `backend/app/schemas/`, stub all 10 `/api/v1` routes, run `make export-openapi`, commit `docs/openapi.json` (**unblocks M3 TS client!**).
- **Hours 12–24**: Write SQLAlchemy 2.1 ORM models + initial Alembic migration (13 tables); ship `ports.py` & `mocks.py` (30 creators); build `wikimedia_trends.py` (compliant `User-Agent`) & load M3's `geo=IN` CSVs into `topic_trends`.
- **Hours 24–48**: Complete Goal Parser (20+ tests) + Trend Scout `forecaster.py` wired to `GET /trends`; run 20-min Opus architecture review.
- **Day 5**: Complete Pricing Engine + HiGHS MILP (25+ invariant tests + brute-force parity check to `1e-6` on 5-creator fixtures).
- **Day 6–7**: Elastic relaxation + Evidence Builder + `/explain` + Orchestrator + `/revise` (instant ₹10L→₹6L diff).
- **Day 8**: Flip `INTEL_ADAPTER=local` & `AUDITOR_ADAPTER=local`; resolve real-data edge cases; Opus audit.
- **Day 9–10**: Run **Check 4** (`make eval-check4`); failure-injection tests (429 fallback, Neon wake, agent timeout, `make purge-yt`); Opus leakage audit.
- **Day 11–14**: Deploy backend container to **Google Cloud Run 1 GiB** (fallback: Railway); verify fresh-clone `docker compose up`, `pip-audit` clean, and cut `v1.0.0` tag.

---

## 4. Non-Negotiable Test Tiers (`backend/tests/`)

1. **Optimizer Invariants** (50 randomized & boundary pools): budget cap, slot precedence, concentration cap, guardrails, determinism, brute-force 5-creator match, Phase-1 elastic slack.
2. **Goal Parser & LLM Resilience**: lakh/crore/k regex overrides, gibberish `422`, mocked 429/timeout fallback, Claude `schema_enforcement_failed` guard.
3. **Leakage Guards**: Trend Scout drops `week_start > as_of_date`; Check 4 enforces `feature_cutoff_at < eval_window_start`.
4. **API Contracts & Migrations**: `alembic upgrade head` + all 10 `/api/v1` endpoints + contract tests for M1 & M3 adapters.
5. **Security & Compliance**: `ruff`, `mypy` strict, `pip-audit`, zero secrets in logs, `purge_expired_youtube.py` unit test.
