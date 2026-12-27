# Member 3 Guide (YOU) — Campaign Auditor, AI-Native Frontend, Grounded Narrator & Live Demo

> **Quick Summary**: You own **Agent 3 (Campaign Auditor)**, the **AI-Native React Frontend**, the **Grounded LLM Narrator** (with numeric regex verifier), **End-to-End Pushback & UX Testing**, the **initial repo bootstrap** (done!), the **Live Prototype (Vercel)**, and the **2-Minute Demo Video**.

---

## 1. Your Ownership & Directories

- `ml/campaign_auditor/` — `isolation_forest.py`, `brand_fit.py` (offline MiniLM embeddings), `rules.py` (safety keyword filter + non-accusatory warning templates), fixtures
- `frontend/` — React 19 + TypeScript 5.9 + Vite 7 + Tailwind CSS v4 + TanStack Query + shadcn/ui + generated `src/api/generated/schema.d.ts`
- `backend/app/adapters/auditor_local.py` — In-process adapter implementing M2's `CampaignAuditorPort` (Contract B)
- `backend/app/adapters/narrator.py` — Grounded LLM Narrator + post-generation regex numeric verifier (template fallback on mismatch)
- `data/trends_csv/` — 25–30 attributed `geo=IN` Google Trends CSV exports (exported Day 2 for M2)
- `docs/DEMO_SCRIPT.md` — 120-second demo video storyline & recording plan

---

## 2. Core Technical Specifications

### A. Campaign Auditor (`ml/campaign_auditor/` — Contract B)
- **Unsupervised Anomaly Detection**: `scikit-learn` `IsolationForest` (`n_estimators=200`, `max_samples=256`, fit strictly on training/baseline split — zero leakage!) combined with peer-tier z-scores over:
  - `engagement_per_view = (likes + comments) / max(views, 1)`
  - `comment_to_like_ratio`
  - `views_to_followers_ratio`
  - `view_spike_cv` (coefficient of variation / dispersion)
- **Brand-Fit & Safety**: Pre-compute creator content embeddings **offline** using `sentence-transformers` (MiniLM) and store in Postgres so the runtime Cloud Run image omits PyTorch and stays lean. Score cosine similarity against the campaign brief (`[0.0, 1.0]`). Pair with deterministic brand-safety keyword gate (`safety_pass: bool`).
- **CRITICAL ETHICS RULE**: All warnings & evidence **must be non-accusatory** — frame anomalies strictly as *statistical patterns warranting manual review prior to contracting*, **never** as proof of fraud or bot purchasing. Include `limitations` caveat noting reliance on public post counts.
- Exact JSON schema: see **Contract B** in [API_CONTRACTS.md](API_CONTRACTS.md).

### B. Grounded LLM Narrator (`backend/app/adapters/narrator.py`)
- Calls `gemini-helium` receiving **ONLY** the serialized deterministic `DecisionEvidence` JSON from M2's MILP solver — **zero raw free-text guesses**.
- **Post-Generation Numeric Regex Verifier**: Extract every rupee amount, post count, view/engagement number, and percentage from the LLM prose and assert each exists verbatim in the solver payload. If **any** number is fabricated or mismatched (or on HTTP 429/timeout/`schema_enforcement_failed`), reject the LLM text and return a crisp **deterministic template explanation** with `grounding_verified = false` / `"template_fallback"`.
- Never send PII to Gemini free tier.

### C. AI-Native Frontend (`frontend/`)
Remember the official PDF **"What to avoid" (p. 9)** — we must NOT look like a creator search engine, analytics dashboard, or unconstrained chatbot!

**Core Screens & Interactive Flows** (aligned with 40% *AI-Native Experience* rubric):
1. **Goal Entry & Selective Clarification**: Start with a clean natural-language brief input (*no* multi-field search form!). Show parsed intent as editable structured chips (`₹10,00,000`, `4 weeks`, `Balanced 50/50`, `Suspicious-Engagement Guardrail ON`) + disclosed safe-default badges. Ask ≤2 blocking follow-up questions with quick-pick chips (e.g., `₹6,00,000` / `₹10,00,000`).
2. **Three-Agent Convergence View (One Clear Answer)**: Not three disconnected reports! Show compact live agent badges (**Trend Scout** rising topic + 80% PI sparkline; **Influencer Intel** Low–Med–High range bars; **Campaign Auditor** fit/reliability/review flags) converging into **one ranked spending plan**.
3. **Campaign Allocation Canvas**: KPI strip (Spend, Utilization %, Creators/Posts, Low–Med–High Views & Engagement, CPM/CPE), creator allocation rows with **simulated price badge**, expandable *"Why 2 posts, not 3?"* marginal-utility breakdown, and **Guardrail Exclusion Panel** clearly highlighting **agent disagreements** (e.g., `CR-06`: hot trend + strong reach, *but* flagged for review).
4. **Interactive Pushback & Live ₹6L Adaptation**:
   - **Budget Slider + `₹6L` / `₹10L` Quick Toggle** → calls `POST /plans/{id}/revise` → shows instant **Plan v1 vs. Plan v2 side-by-side deltas** (`-₹4,00,100`, dropped creators, trimmed 2nd posts).
   - **Objective Switcher** (`Balanced` / `Reach-First` / `Engagement-First` / `Trend-Focused`).
   - **Pushback Drawer** (*"Why not this creator?"* → calls `GET /plans/{id}/explain/{creator_id}` → displays exact counterfactual swap + one-click **Force Include** with explicit guardrail-override confirmation badge if filtered).
5. **Constraint Conflict Resolver Modal**: When M2 returns HTTP 422 (`OPTIMIZATION_INFEASIBLE`), show human-readable slack diagnosis and **3 clickable recovery patches** instead of an error screen.
6. **Baseline Comparison Panel**: Toggle **Our Plan vs. Most-Followed Baseline** (plus Check 4 summary view) under identical budget & assumed prices.

---

## 3. Your First 48 Hours & Key Milestones

- **Hours 0–4**: Bootstrap repo & push to GitHub so M1 & M2 can fork ✅; generate Gemini AI Studio API key (`gemini-helium`, check RPM/RPD); scaffold `frontend/` with Vite 7 + React 19 + TypeScript 5.9 + Tailwind v4 (`@tailwindcss/vite`) + shadcn/ui; wireframe core screens.
- **Hours 4–12**: Export 25–30 attributed `geo=IN` Google Trends CSVs (12–24 months) from `trends.google.co.in` into `data/trends_csv/` (include *Data source: Google Trends* note; chain comparisons via anchor term since each export normalizes 0–100); run `make gen-client` once M2 commits `docs/openapi.json`; build app shell.
- **Hours 12–24**: Build Brief Input + `CampaignSpec` Confirmation UI wired to stubbed `POST /api/v1/campaigns/parse`; prototype `ml/campaign_auditor/` feature extraction on M1's anonymized Indian YT Parquet.
- **Hours 24–48**: Complete Isolation Forest anomaly scorer + offline MiniLM embeddings; lead 30-min **Day-2 Integration Checkpoint** (browser brief → Parser → Neon DB → live Trend Scout).
- **Day 5**: Build Main Campaign Canvas UI against M2's 30-creator mocks.
- **Day 6**: Build Grounded Narrator + regex numeric verifier; connect UI to live `POST /campaigns/{id}/plans`.
- **Day 7**: Build Budget Slider (`₹6L`/`₹10L`), Pushback Drawer, and Plan v1 vs. v2 diff view.
- **Day 8**: Merge `AuditorLocalAdapter` + `NarratorAdapter` (zero mocks!); test 10 diverse briefs verifying zero invented numbers.
- **Day 9–10**: Add Baseline Comparison panel; run UX walkthrough (unclear brief, vague brief, infeasible ₹2L budget, force-include flagged creator); polish loading states & Conflict Resolver modal.
- **Day 11–12**: Deploy frontend to **Vercel Hobby** pointing to Cloud Run URL; verify HTTPS latency; run 5-scenario QA pass; rehearse 2-min demo on live API.
- **Day 13–15**: Record & edit crisp **2-minute Demo Video** ([DEMO_SCRIPT.md](DEMO_SCRIPT.md)), verify public playback permissions, pre-warm deployment, and submit!

---

## 4. Done Checklist for Member 3

- [ ] Initial repo created & pushed; `CODEOWNERS` filled in with real GitHub handles once teammates join
- [ ] 25–30 attributed `geo=IN` Google Trends CSVs handed off to M2
- [ ] `ml/campaign_auditor/` uses Isolation Forest + z-scores + offline MiniLM embeddings with **strictly non-accusatory wording**
- [ ] `narrator.py` passes fidelity tests catching any fabricated rupee/view/percentage value
- [ ] Generated TS API client in sync (`npx tsc --noEmit` & `npm run build` pass cleanly)
- [ ] Frontend clearly distinguishes *AI-native co-pilot* (not search engine / dashboard / chatbot) & shows simulated badges
- [ ] Live Vercel URL connected to Cloud Run API; **2-minute video** follows unclear goal → confident decision with real outputs
