# Mathematical Specifications — Goal Parser, Trend Scout, Pricing & HiGHS MILP

---

## 1. Goal Parser (Hybrid LLM + Deterministic Firewall)

| Sub-Task | Owner | Rationale |
| :--- | :--- | :--- |
| Extract semantic fields (category, persona, positioning, keywords, intent cues) | `gemini-helium` structured JSON (`low` thinking, `<1.5s`) | Handles colloquial phrasing cleanly |
| Extract & normalize Indian currency (`₹10 lakh`, `10L`, `10,00,000`, `0.1 Cr`) | Deterministic Regex Normalizer | Prevents LLM lakh/million zero-drop errors; regex overrides discrepancies and logs `currency_discrepancy_corrected` |
| Map objective cues → `(w_V, w_E)` & `λ` | Deterministic Policy Lookup | Guarantees repeatable optimization weights |
| Enforce numerical bounds & reject gibberish/non-campaign text | Pydantic v2 + Input Gate (`422`) | Trim, cap at 2,000 chars, wrap in `<campaign_brief>...</campaign_brief>` XML tags |
| Decide whether to ask ≤2 follow-up questions | Deterministic Materiality Policy | Ask only when missing field breaks eligibility or feasibility |
| Invent prices, views, or creator picks | **PROHIBITED BY SCHEMA** | `RawGoalExtraction` omits all numeric prediction/creator fields |

**Currency Regex**:
`(?:₹|rs\.?|inr)\s*([\d,.]+)\s*(lakh|lac|l|crore|cr|k)?`

**Objective Policy Lookup**:
- `maximize reach` → `max_reach` (`w_V = 0.85`, `w_E = 0.15`)
- `maximize engagement` → `max_engagement` (`w_V = 0.15`, `w_E = 0.85`)
- `maximize engagement and reach` → `balanced` (`w_V = 0.50`, `w_E = 0.50`)
- `launch buzz / riding trends` → `trend_focused` (`w_V = 0.45`, `w_E = 0.55`, rising-topic spend floor `0.75`)
- `"avoid suspicious engagement"` → `avoid_high_anomaly = True`, `min_reliability = 0.75`, `λ = 0.35` (`0.50` for conservative briefs)

**Selective Follow-Up Policy**:
- **Blocking (ask required)**: `budget_inr` (quick-pick chips: `₹6,00,000` / `₹10,00,000`), `product_category` only when the brief names no known product and the Auditor's embeddings are unavailable.
- **Closest kind (no follow-up)**: a brief that names no known product uses the creator kind whose ten best creators fit it best, disclosed as an inferred default that the manager can change. In every case the kind's description is added to the brief's embedding at half weight, and creators of other kinds need a raw cosine 0.083 higher (fit 0.80 instead of 0.70).
- **Disclosed safe defaults (no follow-up)**: `platforms=["youtube"]`, `geo_country="IN"` (if ₹/lakh/India detected, else `"GLOBAL"`), `campaign_duration_weeks=4`, `avoid_high_anomaly=True` (`min_reliability=0.75`), `objective_mode="balanced"` (ask only if zero goal words).

**Claude 5.6 Fallback Guard**: Always verify `response.stop_reason == "end_turn"` before parsing JSON (Claude 5.6 can return HTTP 200 with `stop_reason: "schema_enforcement_failed"`), and strip nonstandard schema keywords such as `nullable`.

---

## 2. Trend Scout (`statsmodels` Damped Holt)

For each canonical `topic_slug` (25–40 per vertical), align weekly series strictly where `week_start <= as_of_date`:
1. **Google Trends India (`geo=IN`) CSV exports** — 50% weight (attributed `Data source: Google Trends`)
2. **In-Corpus YouTube Topic Velocity** — 30% weight (upload volume + median-view acceleration)
3. **Wikimedia Analytics Pageviews API** (`en.wikipedia`, CC0, `agent=user`) — 20% weight

Scale each available stream to its own peak (= 100) strictly on weeks completed by `as_of_date` (`week_start + 7d <= as_of_date`), combining via availability-reweighted blend into `composite_index ∈ [0, 100]`.

> Peak scaling replaces the original min-max scaling. Min-max puts the series minimum at 0, so a small rise from a quiet period would be reported as growth of several hundred percent. Peak scaling keeps ratios, so $\hat{g}$ is a real percentage. Streams that lag the newest one by more than 3 weeks, or cover both under 50 weeks and under 80% of the longest history, are left out. The blend starts where every stream it uses has data.

**Forecast & Uncertainty**:
1. Fit `Holt(y, damped_trend=True, initialization_method="estimated")` and forecast `h = campaign_duration_weeks` (default `4`).
2. Raw forecasted growth:
   $$\hat{g} = \frac{\hat{y}_h - \bar{y}_{\text{base}}}{\max(\bar{y}_{\text{base}}, 1.0)}$$
   where $\bar{y}_{\text{base}}$ is the trailing 4-week mean.
3. Run 1,000 residual-bootstrap draws via `fit.simulate(nsimulations=h, repetitions=1000, error="add")` for empirical 80% PI `[PI80_low, PI80_high]`.
4. Combine relative width $w_{\text{rel}} = (\text{PI80\_high} - \text{PI80\_low}) / \max(\hat{y}_h, 1.0)$ with series maturity $\min(\text{len}(y)/26, 1.0)$ into bounded confidence $c \in [0.15, 0.95]$.
5. **Fallbacks**: `len(y) < 12` → damped EMA (`c <= 0.50`); cold start (no history) → `direction="stable"`, `c=0.15`, `M_trend=1.00`.
6. **Direction**: `"rising"` if $\hat{g} \ge +5\%$ and `PI80_low >= 0.80 × base` (flag high-momentum rising at $\hat{g} \ge +15\%$); `"declining"` if $\hat{g} \le -5\%$; else `"stable"`.
7. **Bounded MILP Multiplier**:
   $$M_{\text{trend}} = \operatorname{clip}(1.0 + c \times \hat{g},\; 0.75,\; 1.35)$$

---

## 3. 2026 India Simulated Pricing Regimes

Because actual negotiated creator invoices are private, creator prices are transparently simulated (`is_simulated=true`) across three stress-test regimes:

- **Regime A (Primary Sub-Linear Follower Power Law)**: $c_{i,1} = \operatorname{round}_{500}(65 \times F_{i,t_c}^{0.62})$
- **Regime B (Agency-Premium Macro Curve)**: Steeper exponent $\beta = 0.72$, anchored to equal Regime A at 50,000 followers (talent-manager commissions + macro demand)
- **Regime C (Historical-View Linear CPM — Strictest Stress Test)**: $c_{i,1} = \operatorname{round}_{500}(0.60 \times \text{median\_prior\_views}_{i,\le t_c})$

All regimes have a ₹2,000 floor.

**Multi-post bundle pricing** ($k \in \{1, 2, 3\}$): $c_{i,k} = \operatorname{round}_{50}(c_{i,1} \times b_k)$ with $b = [1.00, 0.90, 0.85]$ so $c_{i,1} \ge c_{i,2} \ge c_{i,3}$.

---

## 4. HiGHS MILP Budget Optimizer (`scipy.optimize.milp`)

Let $i \in \{1, \dots, N\}$ index creators and $k \in \{1, \dots, K_{\max}\}$ ($K_{\max} = 3$) index sequential post slots.

### Decision Variables
- Binary $z_{i,k} \in \{0, 1\}$: `1` iff campaign purchases creator $i$'s $k$-th post.
- Total posts per creator: $x_i = \sum_{k=1}^{K_{\max}} z_{i,k} \in \{0, 1, 2, 3\}$. Selection indicator: $z_{i,1}$.

### Valuation (Diminishing Returns + Downside Risk + All 3 Agents)
- Diminishing-return multipliers: $\delta = [1.00, 0.72, 0.48]$
- Risk-adjusted predictions ($\lambda \in [0, 1]$, default `0.35`):
  $$V_i^{\text{risk}} = (1 - \lambda) V_{i,\text{med}} + \lambda V_{i,\text{low}}, \qquad E_i^{\text{risk}} = (1 - \lambda) E_{i,\text{med}} + \lambda E_{i,\text{low}}$$
- Effective slot valuations:
  $$v_{i,k}^{\text{eff}} = \delta_k \cdot V_i^{\text{risk}} \cdot M_{\text{trend},i} \cdot f_i \cdot r_i, \qquad e_{i,k}^{\text{eff}} = \delta_k \cdot E_i^{\text{risk}} \cdot M_{\text{trend},i} \cdot f_i \cdot r_i$$

### Two-Phase Utopia-Normalized Objective
- **Phase A (Utopia Anchors)**: Over identical feasible region $\Omega$, compute $V^* = \max_{z \in \Omega} \sum v_{i,k}^{\text{eff}} z_{i,k}$ and $E^* = \max_{z \in \Omega} \sum e_{i,k}^{\text{eff}} z_{i,k}$.
- **Phase B (Pareto-Normalized Objective)**:
  $$\max_{z \in \Omega}\; U(z) = \sum_{i,k} \left[ w_V \frac{v_{i,k}^{\text{eff}}}{\max(V^*, \varepsilon)} + w_E \frac{e_{i,k}^{\text{eff}}}{\max(E^*, \varepsilon)} \right] z_{i,k}$$

### Eight Constraint Families
1. **Budget Cap**: $\sum_{i,k} c_{i,k} z_{i,k} \le B$
2. **Slot Precedence**: $z_{i,k} - z_{i,k-1} \le 0$ for $k \in \{2, 3\}$
3. **Creator Count Bounds**: $N_{\min} \le \sum_i z_{i,1} \le N_{\max}$ (default `4–10` at ₹10L; `3–10` at ₹6L)
4. **Single-Creator Concentration Cap**: $\sum_k c_{i,k} z_{i,k} \le \rho_{\max} B$ (default $\rho_{\max} = 0.35$)
5. **Brand-Fit & Safety Bounds**: $\text{ub}(z_{i,k}) = 0$ if $f_i < f_{\min}$ (`0.70`) or `safety_pass == False`
6. **Reliability & Anomaly Bounds**: $\text{ub}(z_{i,k}) = 0$ if $r_i < r_{\min}$ (`0.75`) or (`avoid_high_anomaly` and `anomaly_severity == "high"`)
7. **Rising-Topic Spend Floor**: $\sum_{i \in R, k} c_{i,k} z_{i,k} - \theta_{\text{rise}} \sum_{i,k} c_{i,k} z_{i,k} \ge 0$, where $R = \{i : \hat{g}_i \ge 15\%\}$, default $\theta_{\text{rise}} = 0.60$
   - When this floor is only a system default and no feasible plan exists with it, it is dropped and reported in `provenance_flags.relaxed_defaults`. A floor the manager asked for is never dropped silently.
8. **Manager What-If Overrides**: $\text{lb}(z_{i,1}) = 1$ for `force_include` (explicit `override_guardrails=True` required if filtered; `safety_pass == False` can never be overridden); $\text{ub}(z_{i,k}) = 0$ for `force_exclude`

### Infeasibility Recovery (Phase-1 Elastic Relaxation)
If Phase A is infeasible, solve an elastic MILP adding non-negative slacks ($s_{\text{budget}}, s_{\text{cap},i}, s_{\text{min\_creators}}, s_{\text{rising}} \ge 0$) minimizing:
$$10^4 s_{\text{min\_creators}} + 10 \frac{s_{\text{budget}}}{B} + 5 \sum_i \frac{s_{\text{cap},i}}{B} + 2 \frac{s_{\text{rising}}}{B}$$
Completes in `<10 ms`, returning HTTP 422 with exact minimal relaxation suggestions (clickable recovery patches in the UI).

---

## 5. Worked Verification Summary (*Simulated 12-Creator Pool*)

> **Simulated Verification Data**: These 12 creators, prices, forecasts, and audit scores are fictional benchmarks calibrated to 2026 Indian rate bands — **not** real creator data and **not** Validation Check 4 results.

| Scenario | Budget (₹) | Spend (₹) | Creators / Posts | Expected Views [Med] | Expected Eng [Med] | CPM (₹) | CPE (₹) | Key Behavior |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1: Primary Balanced (50/50)** | 10,00,000 | 9,97,850 (99.8%) | 7 / 13 | 1.69M (1.27M–2.21M) | 116.5K (83.3K–157.9K) | ₹590.60 | ₹8.56 | Excludes CR-06 (high anomaly), CR-08 (fit 0.62), CR-10 (fit 0.28), CR-12 (rel 0.68), CR-07 (economic trade-off) |
| **S2: Adapted ₹6L Plan (50/50)** | 6,00,000 | 5,97,750 (99.6%) | 6 / 8 | 1.08M (0.82M–1.41M) | 75.6K (54.0K–102.6K) | ₹553.47 | ₹7.90 | 40% cut retains 63.9% views & 64.9% eng by pruning 2nd posts & CR-11 |
| **S3: Reach-First (85/15)** | 10,00,000 | 9,89,300 (98.9%) | 7 / 10 | 1.96M (1.46M–2.57M) | 109.8K (78.1K–149.3K) | ₹504.59 | ₹9.01 | Pulls in CR-07 (Campus Comedy Macro) for +271K views vs. S1 |
| **S4: Force Include CR-07** | 10,00,000 | 9,98,050 (99.8%) | 6 / 11 | 1.86M | 108.1K | ₹535.50 | ₹9.23 | Exact counterfactual: +174.2K views, −8.4K eng |
| **S5: Exclude CR-05** | 10,00,000 | 9,98,850 (99.9%) | 7 / 13 | 1.94M | 109.9K | ₹515.10 | ₹9.09 | Reallocates ₹3,13,500 into CR-07 (1) + CR-04 (2nd post) |
| **Top-Followed Baseline** | 10,00,000 | 9,92,000 (99.2%) | 4 / 4 | 1.36M | 59.6K | ₹730.49 | ₹16.64 | Buys CR-08, CR-06, CR-10; S1 achieves +24.4% views, +95.5% eng, −48.6% CPE |

*(Also verify HiGHS solutions against exhaustive brute-force enumeration on small 5-creator fixtures to tolerance `1e-6` during Phase Gate M4.)*
