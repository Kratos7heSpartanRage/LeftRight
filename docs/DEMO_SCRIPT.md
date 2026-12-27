# Demo Video Script (2 Minutes) & 5-Page PDF Outline

---

## 1. Two-Minute Demo Video Storyline (Lead: Member 3, Verified by Member 2)

> **Official 9-Page PDF Requirement (p. 9)**: *"Demo video of **2 minutes** that follows one manager from an **unclear goal** to a confident decision."*  
> Record strictly against the **live deployed prototype** displaying **real ML + HiGHS solver outputs** (no fabricated mock slides; hide all creator real names — use pseudonymous IDs like `CR-05` / anonymized aliases).

| Timestamp | Beat | On-Screen Action & Voiceover Focus |
| :-: | :--- | :--- |
| **0:00–0:20** | **Unclear Goal → Selective Clarification** | Brand manager types an underspecified brief: *"Launching a sunscreen for college students in India — help me plan creators."* System infers category (`beauty_skincare`), audience (`18–24 college students`), and safe defaults — asks **only** the blocking question (*"What is your budget?"*) with quick-pick chips (`₹6,00,000` / `₹10,00,000`). Manager selects **₹10,00,000** (and says *"avoid suspicious engagement"*). |
| **0:20–0:45** | **Three Agents Converge (+ Disagreement!)** | Click **Generate Plan**. Unified evidence cards show **Trend Scout** (`invisible_gel_sunscreen` rising w/ 80% PI), **Influencer Intel** (real LightGBM + MAPIE Low–Med–High ranges), and **Campaign Auditor** flagging `CR-06` (strong reach & trending topic, **but** elevated engagement dispersion requiring manual review) and filtering off-topic `CR-10` — showing *how the disagreement is settled*. |
| **0:45–1:05** | **₹10L Optimal Plan & Baseline Contrast** | Display HiGHS allocation (e.g., 7 creators, 13 posts, ~99.8% spend, Low–Med–High views & engagement). Expand one creator card showing marginal utility per ₹1L explaining *why 2 posts, not 3*. Toggle **Baseline Comparison** vs. naive Top-Followed selection under identical budget & prices. |
| **1:05–1:30** | **Pushback & Live Counterfactual** | Manager clicks excluded macro creator `CR-07`: *"Why not this creator?"* Backend runs a `<15 ms` counterfactual MILP showing exact swap trade-off (views gained vs. engagements sacrificed + displaced creators), with a one-click **Force Include** option (and warning badge if overriding a risk guardrail). |
| **1:30–1:50** | **Live ₹6,00,000 Adaptation** | Manager drags/clicks budget cut to **₹6,00,000**. In `<200 ms`, HiGHS recalculates — trimming diminishing-return 2nd posts to preserve top first-post efficiency, showing exact **Plan v1 vs. Plan v2 deltas**. |
| **1:50–2:00** | **Credibility Close** | Flash the reproducible **Validation Checks 1–4** summary (real historical YouNiverse posts, honest non-causal note, pseudonymized IDs) + live prototype & GitHub repo URL. |

---

## 2. Five-Page Technical PDF Report Outline (Lead: Member 1, Sections from M2 & M3)

> **Official 9-Page PDF Requirement (p. 9)**: *"PDF report of **up to 5 pages** covering your data, model, test results and limits."* Keep **total length strictly ≤ 5 pages** (including references/citations). Build sources go in `docs/report_src/`.

- **Page 1 — Problem, Architecture & Legal Data Provenance** (M1 + M2)
  - AI-native campaign planning paradigm & one-way numerical firewall diagram
  - Dual-provenance sources (YouNiverse v1.1 CC BY 4.0, YouTube Data API v3 w/ 30-day TTL, Wikimedia CC0, attributed Google Trends `geo=IN` CSV)
  - Temporal leakage controls & HMAC-SHA256 pseudonymization
- **Page 2 — Influencer Intel & Validation Checks 1–3** (M1)
  - Strictly causal lag-feature engineering & `log1p` LightGBM Quantile + MAPIE CQR (`[P10, P50, P90]`)
  - **Check 1** (temporal split, disclosing YT API `subscriberCount` omission)
  - **Check 2** (vs. **both** creator's recent average **AND** LLM guessing baseline)
  - **Check 3** (80% interval empirical coverage PICP + tier breakdown + honest failure slices)
- **Page 3 — Trend Scout & Campaign Auditor** (M2 + M3)
  - Trend Scout: composite index, Damped Holt + 1,000-draw bootstrap 80% PI, bounded `M_trend ∈ [0.75, 1.35]`
  - Campaign Auditor: unsupervised Isolation Forest + peer-tier z-scores (non-accusatory!), MiniLM brand fit, safety gate & agent disagreement precedence rule
- **Page 4 — HiGHS MILP Optimization & Explainability** (M2 + M3)
  - Binary post-slot formulation, diminishing returns, bundle pricing, downside risk adjustment, two-phase Utopia normalization, 8 constraint families, Phase-1 elastic relaxation
  - Deterministic Evidence Trace, counterfactual swaps & Grounded Narrator regex numeric verifier
- **Page 5 — Validation Check 4 Results, Limits & References** (M2 + M1)
  - Multi-window YouNiverse Check 4 across ₹10L & ₹6L and **all 3 pricing regimes (A, B, C)** with 95% paired bootstrap CIs vs. Top-Followed baseline
  - Honest scientific scope & mandatory non-causal disclaimer, simulated-input disclosure, privacy posture, and compact references
