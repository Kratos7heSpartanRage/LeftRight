# Requirements Checklist — Verified Against Official EnCode 2027 PDF

> **Status: 100% VERIFIED**  
> The 95-page Engineering Blueprint was drafted without the 9-page official Problem Statement PDF attached and flagged 4 items as *Unverified*. Both PDFs have now been cross-checked, and **every requirement below is verified directly against `EnCode · Live2.ai Problem Statement 2027 (01–09 / 09)`**.

---

## Critical Discrepancies Caught Between Blueprint & Official 9-Page PDF

| # | Area | Blueprint Assumption | Official 9-Page PDF Requirement | Action Required |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Validation Check 2** | Only mentioned recent-average baseline | **Two simple baselines required**: (1) creator's own recent average, **AND (2) a language model asked to guess from the same information** | **Member 1** must add an LLM zero-shot/few-shot prediction baseline for Check 2 alongside trailing median |
| 2 | **Validation Check 3** | Interval coverage threshold unverified | *"If you give an **80% range**, about 80% of real results should fall inside it."* | `[P10, P50, P90]` (80% CQR interval) matches perfectly — report empirical PICP directly |
| 3 | **Demo Video Storyline** | Starts from well-formed sunscreen brief | *"follows one manager from an **unclear goal** to a confident decision"* | **Member 3** should open with an underspecified/unclear brief (or show selective clarifying/inferred intent) before arriving at the final plan |
| 4 | **Repo Bootstrap Owner** | Assigned initial repo creation to M2 | Team decision: **Member 3 creates & pushes initial repo** so M1 & M2 can fork; M2 leads ongoing backend, CI & reproducibility | Already reflected in member guides & `CODEOWNERS` |
| 5 | **5-Page PDF Rules** | Unknown if references/appendices counted | *"PDF report of **up to 5 pages** covering your data, model, test results and limits"* (no mandatory template/citation format) | Keep the entire submitted PDF strictly ≤ 5 pages total (including references) to stay safely compliant |

---

## Complete Verified Requirements Matrix

| # | Requirement Area | Requirement Detail (Official PDF Source) | Status | Primary Owner |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **Natural-language goal input** | Start from the manager's goal written in a sentence or two — no search forms or rigid filters (p. 3–4) | Verified (p. 3–4) | M2 + M3 |
| 2 | **Selective clarification** | Work out what matters for this brand; ask **only when the answer would change the plan** (p. 3) | Verified (p. 3) | M2 + M3 |
| 3 | **Core 8-step product loop** | Understand goal → identify growing topics (Trend Scout) → predict performance w/ low–high range (Influencer Intel) → audit trust & brand fit (Campaign Auditor) → recommend creators & rupee spend → predict measurable results → explain choices, trade-offs & what could prove it wrong → recalculate on pushback/budget cut (p. 4–5) | Verified (p. 4–5) | All 3 |
| 4 | **Demonstration budgets** | Primary example: **₹10,00,000**; live adaptation: *"Cut the budget to **₹6,00,000**"* and *"Why not this creator?"* (p. 4) | Verified (p. 4) | M2 + M3 |
| 5 | **Three named agents & disagreement** | **Trend Scout**, **Influencer Intel**, **Campaign Auditor** behind **one clear answer, not three reports**; explicitly settle & explain disagreements (e.g., fast-growing topic + suspicious numbers) (p. 2, 5) | Verified (p. 2, 5) | All 3 |
| 6 | **Real-post ML requirement** | Influencer Intel **must use a model trained by our team on real posts with real outcomes** (fine-tuning counts; prompting alone does NOT), producing a low-to-high range; the plan must change when predictions change. The other two agents can be simple (p. 5–6) | Verified (p. 5–6) | M1 |
| 7 | **Numerical firewall around LLMs** | Use an LLM for understanding, reasoning & conversation. **It must not invent numbers**: every figure must come from models, data, or the manager. Label simulated figures (p. 6) | Verified (p. 6) | M2 + M3 |
| 8 | **Permitted data & simulations** | Public data we are allowed to use, with source stated. Small, partial, or older data is fine (may treat a past date as today). Creator prices, brands, and campaigns may be simulated with transparent labels (p. 6) | Verified (p. 6) | All 3 |
| 9 | **Validation Check 1 (Temporal Split)** | Train on older posts, test on newer ones using only what was known before each post went live. Disclose any field (e.g., follower count) recorded later (p. 7) | Verified (p. 7) | M1 |
| 10 | **Validation Check 2 (Two Baselines)** | Compare with **(a) creator's own recent average**, AND **(b) a language model asked to guess from the same information** (p. 7) | Verified (p. 7) | M1 |
| 11 | **Validation Check 3 (Confidence Calibration)** | If we give an **80% range**, ~80% of real results should fall inside it. Report honestly where the model fails (p. 7) | Verified (p. 7) | M1 |
| 12 | **Validation Check 4 (Plan Backtest)** | On those later posts, compare real results of our picks vs. most-followed creators under the same budget and assumed prices (p. 7) | Verified (p. 7) | M2 |
| 13 | **What to avoid** | NOT a creator search engine or analytics dashboard; NOT a chatbot without a trained model behind it; NOT a strong model without a usable experience (p. 9) | Verified (p. 9) | All 3 |
| 14 | **Ethics, privacy & compliance** | Public creator accounts only (zero scraping/ToS bypass); **hide creators' names in everything submitted**; do not contact creators; suspicious numbers are **indicators to check, not an accusation** (p. 9) | Verified (p. 9) | All 3 |
| 15 | **Deliverable 1: GitHub repo** | Documented code, system design, and steps to reproduce results (p. 9) | Verified (p. 9) | M3 (init), M2 (lead) |
| 16 | **Deliverable 2: Live prototype** | Working web or mobile interface a non-technical manager can use, from goal to approved plan (**notebook/CLI is NOT enough**) (p. 9) | Verified (p. 9) | M3 + M2 |
| 17 | **Deliverable 3: PDF report** | **Up to 5 pages** covering data, model, test results, and limits (p. 9) | Verified (p. 9) | M1 (lead) |
| 18 | **Deliverable 4: Demo video** | **2-minute video** following one manager from an **unclear goal** to a confident decision (p. 9) | Verified (p. 9) | M3 (lead) |
| 19 | **Judging criteria** | **40%** AI-native experience · **40%** Prediction and reasoning · **20%** Technical execution (p. 8) | Verified (p. 8) | All 3 |
| 20 | **Submission timeline** | **15 days after release** (exact deadline/portal dates confirmed in launch announcement; verify on Unstop/official portal) (p. 9) | Verified (verify exact portal timestamp) | All 3 |

---

## Judging Sub-Questions to Satisfy (Official PDF p. 8)

1. **AI-native experience (40%)**
   - Does it feel like working with a capable colleague?
   - Does it understand the goal without making the manager fill in settings?
   - Does it make the decision easier, and adapt when the manager disagrees?
2. **Prediction and reasoning (40%)**
   - Does the trained model, tested on later posts, add something the baselines miss?
   - Does each agent visibly shape the plan, and are disagreements settled sensibly?
   - Can the system justify each recommendation, and is it honest about uncertainty?
3. **Technical execution (20%)**
   - Is the system well put together, and does every model or tool earn its place?
   - Is the prototype stable, and can we reproduce the results?

---

## Explicit Transparency Caveats

1. **Portal Deadline Check**: Public listings noted Round 1 online (Dec 22, 2026–Jan 3, 2027) and Round 2 offline (Jan 6–23, 2027), while the official PDF states *"15 days after release"*. Confirm the exact submission clock in the official organizer portal.
2. **Non-Causal Backtest Scope**: Validation Check 4 is a historical observational backtest on subsequent organic posts; it measures allocation efficiency, **not** causal advertising ROI or sales lift.
3. **Simulated Inputs**: Worked-example creator pools, brand briefs, and creator rate cards are simulated and must always carry explicit `is_simulated=true` badges in the UI and report.
