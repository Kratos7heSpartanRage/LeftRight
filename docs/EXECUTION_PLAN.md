# 15-Day Execution Plan, Risk Register & Team Workflow

---

## 1. Hours 0–48 Launch Plan

| Window | Member 1 (Intel · ETL · PDF) | Member 2 (Backend · Trend · MILP · Check 4) | Member 3 (Auditor · UI · Narrator · Demo) |
| :--- | :--- | :--- | :--- |
| **Hours 0–4** | Create GCP project, enable YouTube Data API v3, start YouNiverse v1.1 download (`df_channels_en`, `df_timeseries_en`, filtered `yt_metadata_en`) | Provision Neon Free Postgres, initialize `backend/pyproject.toml` + `uv.lock` + Dockerfile, draft 13-table ER models & `/api/v1` spec | **Repo bootstrapped & pushed for forking** ✅; review official PDF checklist together; generate Gemini AI Studio key (`gemini-helium`); scaffold `frontend/` (Vite 7 + React 19 + Tailwind v4 + shadcn/ui) |
| **Hours 4–12** | Curate 200–300 public Indian YT creators; run `youtube_api_collect.py` (~800–1,500 units); pseudonymize & verify 20K–30K posts | Write frozen Pydantic v2 DTOs (`backend/app/schemas/`), stub all 10 `/api/v1` endpoints, run `make export-openapi`, commit `docs/openapi.json` | Export 25–30 attributed `geo=IN` Google Trends CSVs into `data/trends_csv/`; run `make gen-client`; build app shell |
| **Hours 12–24** | Build strictly causal lag-feature ETL on YouNiverse (`week < upload_week`); pass leakage unit assertions | Implement SQLAlchemy 2.1 ORM models + initial Alembic migration (13 tables); ship `ports.py` & `mocks.py` (30 creators); build `wikimedia_trends.py` + load `topic_trends` | Build Brief Input & `CampaignSpec` confirmation UI wired to stubbed `/campaigns/parse`; prototype `ml/campaign_auditor/` feature extraction |
| **Hours 24–48** | Train baseline LightGBM median model; record initial Check 1 metrics | Complete Goal Parser (20+ tests) + Trend Scout `forecaster.py` wired to `GET /trends`; 20-min Opus architecture review | Complete Isolation Forest + offline MiniLM embeddings; lead 30-min **Day-2 Integration Checkpoint** (UI → Parser → DB → Trends) |

---

## 2. Day-by-Day 15-Day Matrix

| Day | Member 1 | Member 2 | Member 3 | Milestone |
| :-: | :--- | :--- | :--- | :--- |
| **1** | Enable YT API v3; download YouNiverse | Provision Neon; init `backend/` + `uv`; draft schema | Repo bootstrap (done!), scaffold `frontend/`, wireframe AI-native UX, Gemini key | **M0**: Repo live, CI green, Neon active |
| **2** | Collect 200–300 Indian YT creators; pseudonymize | Freeze `app/schemas/` + `docs/openapi.json`; Alembic 13 tables; 30-creator mocks | Generate TS client; export `geo=IN` Trends CSVs; brief input UI | **M1**: Contract Freeze |
| **3** | Causal lag-feature ETL + leakage assertions | Goal Parser + `POST /campaigns/parse` & `GET /campaigns/{id}` (20+ tests) | Isolation Forest + z-scores (non-accusatory); wire brief input to live API | **M2**: Live brief → DB |
| **4** | Baseline LightGBM median model (Check 1) | Trend Scout ingestion + Damped Holt + bootstrap PI + `GET /trends` | MiniLM Brand-Fit scorer + safety gate; pre-compute embeddings | **M3**: Real trends live |
| **5** | LightGBM Quantile + MAPIE CQR 80% PI (Check 3) | Pricing Engine (Regimes A/B/C) + HiGHS MILP (20+ invariant + brute-force tests) | Main AI-Native Campaign Canvas UI (KPIs, ranges, exclusions) on mocks | **M4**: MILP verified (<20 ms) |
| **6** | **Check 2 (recent-avg + LLM baseline!)** + `IntelLocalAdapter` | Phase-1 Elastic Relaxation + Evidence Builder + Counterfactual `/explain` + Orchestrator | Grounded Narrator (Evidence JSON + regex verifier); wire UI to `/plans` | **M5**: End-to-end ₹10L plan |
| **7** | Tune LightGBM; freeze `lgbm_cqr_v1.0` + model card; PR for adapter | `POST /plans/{id}/revise` (₹10L→₹6L, force include/exclude, diff view) | Interactive Budget Slider (₹6L/₹10L), Pushback Drawer, v1 vs. v2 diff UI | **M6**: Live pushback + ₹6L |
| **8** | Merge `IntelLocalAdapter`; pass CI contract tests | Flip `INTEL_ADAPTER` & `AUDITOR_ADAPTER` → `local`; Opus audit of MILP | Merge `AuditorLocalAdapter` + `NarratorAdapter`; test 10 briefs (zero hallucinated nums) | **M7**: REAL MVP (zero mocks) |
| **9** | Finalize Checks 1–3 charts/tables; commit eval scripts | Build & run **Check 4** (`backtest.py`, 4 cutoffs × 2 budgets × 3 regimes + 95% CIs) | Add MILP vs. Baseline UI panel; UX edge-case walkthrough | **M8**: Checks 1–4 complete |
| **10** | Secondary Check 4 sanity check on Indian YT; draft PDF pp. 1–3 | Failure-injection tests (429, Neon wake, timeout, TTL purge); Opus leakage audit | UI polish, loading states, Conflict Resolver modal, responsive layout | **M9**: **FEATURE FREEZE** |
| **11** | Draft PDF pp. 4–5 using M2/M3 artifacts | Multi-stage Dockerfile; deploy Cloud Run 1 GiB (fallback: Railway); verify `/health` | Deploy Vercel Hobby; verify HTTPS latency & warmup | **M10**: Public live URL |
| **12** | Cross-check PDF vs. `evaluation/*.json`; anonymization audit | E2E smoke test on live URL; clean fresh-clone `docker compose up`; `pip-audit` | 5-scenario UX QA pass; rehearse 2-min demo on live API | **M11**: Reproducible deploy |
| **13** | Finalize 5-page PDF (charts + non-causal disclaimer) | Final Opus audit; cut `v1.0.0` release tag | Record & edit crisp 2-min Demo Video (real outputs only!) | **M12**: All 4 deliverables drafted |
| **14** | Typography, strict ≤5-page check & citation check | Fix QA regressions; verify offline Docker backup & quotas | Polish voiceover/captions; pre-warm deployment | **M13**: Final team sign-off |
| **15** | Submit 5-page PDF & verify link | Submit GitHub repo URL + `v1.0.0` tag + live `/health` | Submit live prototype URL + 2-min video (public playback!) | **FINAL SUBMISSION** |

---

## 3. MUST HAVE vs. STRETCH (Day 9–10 Triage Order)

- **MUST HAVE (Never Cut)**: Modular monolith + 10 endpoints + green CI; Goal Parser w/ regex fallback; Trend Scout Damped Holt + 80% PI; HiGHS MILP w/ ₹10L→₹6L + elastic relaxation + counterfactuals; Real LightGBM + MAPIE CQR + Checks 1–3 (incl. LLM baseline!); Non-accusatory Campaign Auditor + Grounded Narrator w/ numeric verifier + AI-native React UI; Check 4 backtest; 5-page PDF + 2-min demo video.
- **STRETCH (Drop in This Order If Behind)**:
  1. Multi-Platform Simulator Mode (Instagram Reels extrapolated) & PDF Media-Plan Export
  2. BigQuery Macro Breakout Enrichment
  3. SSE Streaming Agent Progress & Free-Text Revision Chat (keep clean structured pushback controls!)

---

## 4. Risk Register (Key High/Critical Risks)

| # | Risk | Mitigation | Fallback |
| :-: | :--- | :--- | :--- |
| 1 | Zenodo download stalls | Hugging Face mirror (`matcav/youniverse`), stream-filter target slices | Train on 20K–30K Indian YT API posts w/ causal lags |
| 2 | Missing historical follower counts on YT API | Use YouNiverse `df_timeseries_en` for Checks 1–4 | Exclude `subscriberCount` on YT API ML splits & disclose |
| 3 | Temporal leakage in ML or Check 4 | Hard `published_at < cutoff` asserts; CI leak-guard tests; Opus audit | Fail PR immediately on overlap |
| 4 | Weak prediction accuracy / wide intervals | Causal lag features, Shorts/Long flag, `log1p` target | Blend w/ empirical-Bayes creator shrinkage baseline |
| 5 | Cherry-picked creator prices | 2026 Indian rate bands + **3 pricing regimes** incl. linear CPM (Regime C) | Expose regime toggle in UI |
| 6 | Incorrect engagement-rate denominator | Standardize `(likes + comments) / max(views, 1)` everywhere | Always show raw counts alongside ER |
| 7 | `pytrends` failure | Ban `pytrends`; use Wikimedia CC0 + Trends `geo=IN` CSV + YT velocity | Serve cached `topic_trends` w/ freshness badge |
| 8 | Conflicting agent signals | Hard safety/reliability pre-solve bounds; never let views override flags | Explicit `override_guardrails=true` w/ visible badge |
| 9 | LLM hallucinations / `schema_enforcement_failed` | One-way numerical firewall + regex INR override + regex narrative verifier | Deterministic regex Goal Parser + template explanations |
| 10 | MILP infeasibility | Phase-1 Elastic Relaxation (<10 ms) | Clickable "Constraint Conflict Resolver" modal |
| 11 | Overcomplicated architecture | Modular Monolith; ban Kafka/K8s/Celery/LangChain | Day-10 Feature Freeze |
| 12 | M1/M2/M3 integration breakage | Day-2 frozen `openapi.json` + generated TS client + contract tests | Toggle `INTEL_ADAPTER=mock` / `AUDITOR_ADAPTER=mock` |
| 13 | Hosting OOM / free-tier pauses | Cloud Run 1 GiB + Neon Free; offline embeddings (no PyTorch at runtime) | Railway trial/free (1 GB RAM) + local Docker backup |
| 14 | Insufficient testing | Unit tests per PR + CI checks on `main` | 10-scenario E2E regression before deploy & video |
| 15 | Overclaiming causal ROI | Separate simulated examples from Check 4; mandatory disclaimer | Day-12 cross-audit of PDF vs. `evaluation/*.json` |
| 16 | Privacy / raw handles / YT TTL | Zero scraping, HMAC-SHA256 IDs, 30-day TTL purge, non-accusatory wording | CI regex scanner checks `evaluation/` for `@handles` |

---

## 5. Git Collaboration Workflow (Fork → Branch → PR)

1. **Member 3** creates & pushes the repository to GitHub.
2. **Member 1 & Member 2** fork the repository, add upstream remote (`git remote add upstream <url>`), and keep `main` synced daily.
3. Short-lived owner-prefixed branches: `m1/cqr-calibration`, `m2/milp-relaxation`, `m3/budget-slider`.
4. **Conventional Commits**: `feat(optimizer): ...`, `fix(parser): ...`, `test(backtest): ...`, `docs: ...`.
5. **Squash-merge daily** into `main` after green CI and ≥1 peer approval (`CODEOWNERS` auto-assigns reviewers). Protect `main` against force pushes.

---

## 6. Dual-Model AI Coding Workflow

- **Routine scaffolding / CRUD / UI / tests**: Antigravity + `gemini-helium` (`medium`/`high` thinking; avoid unnecessary `xhigh` to preserve quota; never paste secrets or PII).
- **High-leverage architecture/math/leakage audits** (2–3 checkpoints/day): `claude-opus-5-6` — Day 2 schema/contracts, Day 5/8 MILP + elastic relaxation, Day 10 Check 4 leakage audit, Day 13 PDF + final security audit.
- **Micro-PR rule**: Scope each generation prompt to 1 module (`<250 lines`) + its tests; forbid edits to frozen `backend/app/schemas/` without team sign-off.
- **Trust nothing unexecuted**: Cross-check MILP against brute force on 5-creator fixtures and test all LLM/statsmodels calls live.
