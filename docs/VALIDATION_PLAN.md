# Validation Plan — Checks 1–4 (Official EnCode 2027 PDF)

The official 9-page Problem Statement PDF (p. 7) requires **four honesty-first checks** — including documenting *where our models fail*:

> *"Run these four checks and report them honestly, including where your model fails."*

---

## Check 1 — Test on Later Posts (Member 1)

- **Official Requirement**: Train on older posts and test on newer ones, using **only what was known before each post went live**. Explicitly disclose any field (such as follower count) recorded later.
- **Implementation**:
  - Primary leakage-free benchmark: **YouNiverse v1.1** with strict temporal split and `week < upload_week` historical subscriber join.
  - Secondary contemporary benchmark: **Indian YouTube Data API v3 cohort** with strictly causal post-lag features (current `subscriberCount` excluded from features and explicitly disclosed).
  - Exclude posts `<21 days` old at crawl time to prevent right-censoring bias.
  - Metrics on `log1p(views)` and `log1p(engagement)` (and back-transformed): **Log-MAE, MAE, RMSE, Spearman rank correlation**.

---

## Check 2 — Compare With Two Simple Baselines (Member 1)

> **CRITICAL CATCH**: The official 9-page PDF explicitly mandates **TWO** baselines:

1. **Baseline A — Creator's Own Recent Average**: Rolling historical median/mean of the creator's prior posts (`published_at < t_post`) on identical temporal test split.
2. **Baseline B — Language Model Guessing From Same Information**: Prompt `gemini-helium` (zero-shot / structured JSON, with zero access to future post metrics) with the **exact same pre-post metadata** (creator tier, trailing summary/topic/format/title) to predict post views and engagement. Evaluate on the exact same test slice (or stratified reproducible subset if API rate-limited, clearly documenting `N` and seed).

Report head-to-head metrics comparing **LightGBM vs. Baseline A vs. Baseline B**, including slices where a baseline ties or beats our model (e.g., cold-start creators with `<5` prior posts).

---

## Check 3 — Check Your Confidence Calibration (Member 1)

- **Official Requirement**: *"If you give an **80% range**, about 80% of real results should fall inside it."*
- **Implementation**:
  - LightGBM Quantile Regressors (`α = 0.10, 0.50, 0.90`) wrapped with **MAPIE Conformalized Quantile Regression (CQR)** on a strict temporal calibration split predating the test set.
  - Report:
    - **Empirical Coverage (PICP)** for `[P10, P90]` — target ≈ **80%**.
    - **Mean/Median Relative Interval Width** (`(P90 − P10) / max(P50, 1)`).
    - **Coverage Breakdown** by creator tier (`nano` / `micro` / `mid` / `macro`) and format (`short` vs. `long_form`), highlighting under-coverage or overly wide intervals honestly.

---

## Check 4 — Test the Plan vs. Most-Followed Baseline (Member 2)

- **Official Requirement**: On those later posts, compare real results of our recommended plan against the **most-followed creators** under the **same budget and assumed prices**.
- **Experimental Design**:
  - Primary benchmark: **YouNiverse v1.1** rolling multi-window walk-forward evaluation across **4 non-overlapping quarterly cutoffs**: `2018-10-01`, `2019-01-01`, `2019-04-01`, `2019-07-01`.
  - Evaluation window: `(t_c, t_c + 60d]` ending ≥30 days before the Oct–Nov 2019 crawl.
  - Strict temporal hygiene: M1 model, Trend Scout, and Auditor all fit/slice strictly `<= t_c`.
  - Active-creator filter applied symmetrically to both strategies (`≥5` prior posts before `t_c`, `≥3` realized posts in window) — explicitly disclosed as a survivorship boundary.
  - Stress-test across **both budgets** (`₹10,00,000` and `₹6,00,000`) and **all 3 pricing regimes** (A: Sub-linear Power Law, B: Agency-Premium Macro, C: Historical-View Linear CPM — strictest stress test).
  - Baseline: Top-Followed creators sorted descending by historical `F_{i,t_c}` (report both 1-post-per-creator and up-to-3-posts variants).
  - Realized outcome = raw sum of actual views & engagements (`likes + comments`) across first `x_i*` chronological uploads in `(t_c, t_c + 60d]`.

### Check 4 Metrics
- Realized Total Views (`V_act`) & Total Engagement (`E_act`)
- View-Denominated Engagement Rate (`ER_view = E_act / V_act`) — preferred over follower denominator
- Budget Utilization (%)
- Realized CPM (`₹ / 1K views`) and CPE (`₹ / engagement`)
- Relative Lift (`Δ_%`) with **95% paired bootstrap CIs** (1,000 resamples across `(cutoff, category)` cells)

### Reproducible One-Command Execution
```bash
make eval-check4
# Runs:
# uv run python -m app.services.evaluation.backtest \
#   --dataset youniverse \
#   --cutoffs 2018-10-01,2019-01-01,2019-04-01,2019-07-01 \
#   --budgets 1000000,600000 \
#   --regimes A,B,C \
#   --seed 42 \
#   --out ../evaluation/validation_check_4.json
```

### Check 4 Results

Source: `evaluation/validation_check_4.json`. Pooled lift in realized views [95% paired bootstrap CI], MILP plan vs.
baseline. "All cells" relaxes the minimum-creator rule to 1, so that all 28 campaigns count; the default rule skips
infeasible ones, which flatters the plan. **Quote both columns together.**

| Budget | Regime | Baseline | Default rule | All 28 cells |
|---|---|---|---|---|
| ₹10L | A | Most-followed, 1 post | +306% [+6, +1359], 18 cells | +108% [−40, +535] |
| ₹10L | A | Most-followed, 3 posts | +277% [−2, +1174], 18 cells | +97% [−42, +470] |
| ₹10L | B | Most-followed, 1 post | +226% [+34, +933], 18 cells | +144% [+3, +469] |
| ₹10L | B | Most-followed, 3 posts | +226% [+34, +933], 18 cells | +143% [+3, +470] |
| ₹10L | C | Most-followed, 1 post | +15% [−26, +99], 23 cells | +15% [−24, +89] |
| ₹10L | C | Most-followed, 3 posts | −31% [−59, +40], 23 cells | −31% [−60, +26] |
| ₹6L | A | Most-followed, 1 post | +127% [+6, +362], 23 cells | +85% [−14, +266] |
| ₹6L | A | Most-followed, 3 posts | +126% [+6, +362], 23 cells | +84% [−14, +264] |
| ₹6L | B | Most-followed, 1 post | +148% [−21, +778], 23 cells | +79% [−39, +414] |
| ₹6L | B | Most-followed, 3 posts | +118% [−21, +525], 23 cells | +62% [−39, +308] |
| ₹6L | C | Most-followed, 1 post | +28% [−5, +76], 27 cells | +29% [−5, +73] |
| ₹6L | C | Most-followed, 3 posts | −31% [−60, +25], 27 cells | −31% [−61, +22] |

What this supports:

- When price follows followers (A, B), the plan's estimated views are higher than the most-followed baseline's, but the
  intervals are wide. On all cells only ₹10L regime B excludes zero.
- When price follows past views (C), there is no demonstrated advantage. The 3-post baseline has the higher estimate,
  partly because it spends 94–96% of the budget and the plan 78–83%.
- The LightGBM forecast adds little here: the same optimizer fed each creator's recent median views gets within
  −1% to +7% pooled, and 0% in the median cell.

The run uses a locally rebuilt subset (103,716 posts, 169 creators), not the one behind the committed Checks 1–3. The
JSON's `limitations` list has the other caveats.

---

## Mandatory Non-Causal Disclaimer (Required in PDF Report & README)

> **Honest Scientific Scope**: Validation Check 4 is an **observational historical backtest** measuring whether MILP optimization allocates a fixed simulated budget to creators whose subsequent organic posts achieved higher views and engagement per rupee than a most-followed baseline. Because real sponsored integrations differ from organic posts — ad disclosures, brand creative execution, paid whitelisting, and downstream purchase conversions are unobserved — this experiment validates **historical allocation efficiency, not causal advertising ROI or sales lift**.
