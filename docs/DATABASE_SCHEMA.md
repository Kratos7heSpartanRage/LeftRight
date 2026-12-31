# Database Schema & ER Diagram (PostgreSQL 16+ / Neon Free)

All 13 normalized tables fit comfortably inside Neon Free's 1 GB limit (30K–150K posts + indexes require <150 MB). The schema enforces referential integrity, immutable plan revision history, pseudonymized creator privacy, and YouTube's 30-day retention policy.

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    CREATORS ||--o{ HISTORICAL_POSTS : publishes
    CREATORS ||--o{ PREDICTION_RECORDS : evaluated_in
    CREATORS ||--o{ AUDIT_ASSESSMENTS : audited_in
    CREATORS ||--o{ SELECTED_ALLOCATIONS : allocated_in
    MODEL_VERSIONS ||--o{ PREDICTION_RECORDS : generated_by
    MODEL_VERSIONS ||--o{ AUDIT_ASSESSMENTS : generated_by
    TOPIC_TRENDS ||--o{ CREATORS : primary_topic
    CAMPAIGNS ||--|| CAMPAIGN_SPECS : parsed_to
    CAMPAIGNS ||--o{ OPTIMIZATION_RUNS : plans
    CAMPAIGNS ||--o{ AUDIT_ASSESSMENTS : brand_fit_for
    OPTIMIZATION_RUNS ||--o{ SELECTED_ALLOCATIONS : contains
    OPTIMIZATION_RUNS ||--o{ PLAN_REVISIONS : revises
    OPTIMIZATION_RUNS ||--o{ EVALUATION_RESULTS : benchmarked_in

    CREATORS {
        text creator_id PK "Pseudonymous ID (cr_in_001)"
        text platform "youtube | instagram"
        text external_id_hash UK "Salted HMAC-SHA256 (no raw handle)"
        text display_alias "Anonymized persona label"
        text primary_topic_slug FK
        text tier "nano | micro | mid_tier | macro | mega"
        bigint latest_followers
        text country_code
        timestamptz fetched_at
        timestamptz expires_at "30-day YouTube Policy TTL"
    }

    HISTORICAL_POSTS {
        text post_id PK
        text creator_id FK
        timestamptz published_at
        text content_format "short | long_form | reel"
        text topic_slug
        bigint views_count
        bigint likes_count
        bigint comments_count
        bigint followers_at_publish "Populated on YouNiverse; NULL on YT API"
        boolean is_sponsored_proxy
        timestamptz ingested_at
    }

    TOPIC_TRENDS {
        bigserial id PK
        text topic_slug
        date week_start
        text geo_code
        real composite_index
        real wikimedia_views
        real gtrends_index
        real yt_velocity_index
        real forecast_growth_4w
        real pi80_low
        real pi80_high
        real confidence_score
        real trend_multiplier
        text direction "rising | stable | declining"
    }

    CAMPAIGNS {
        text campaign_id PK
        text raw_brief
        text parser_source
        text status
        timestamptz created_at
    }

    CAMPAIGN_SPECS {
        text campaign_id PK "FK -> CAMPAIGNS"
        bigint budget_inr
        int duration_weeks
        text product_category
        text objective_mode
        real weight_reach
        real weight_engagement
        real risk_lambda
        jsonb constraints_json
        jsonb target_audience_json
    }

    MODEL_VERSIONS {
        text model_version PK
        text agent_type "influencer_intel | trend_scout | campaign_auditor"
        text git_sha
        jsonb training_metrics_json
        timestamptz trained_at
    }

    PREDICTION_RECORDS {
        bigserial prediction_id PK
        text creator_id FK
        text model_version FK
        timestamptz feature_cutoff_at
        real pred_views_low
        real pred_views_med
        real pred_views_high
        real pred_eng_low
        real pred_eng_med
        real pred_eng_high
        real uncertainty_score
    }

    AUDIT_ASSESSMENTS {
        bigserial audit_id PK
        text campaign_id FK
        text creator_id FK
        text model_version FK
        real reliability_score
        real brand_fit_score
        text anomaly_severity "low | medium | high"
        boolean safety_pass
        jsonb evidence_json
        jsonb warnings_json
        timestamptz assessed_at
    }

    OPTIMIZATION_RUNS {
        text plan_id PK
        text campaign_id FK
        text parent_plan_id FK "Nullable for v1"
        int version_num
        text status "optimal | infeasible"
        bigint budget_inr
        bigint total_spend_inr
        text pricing_regime
        real solver_time_ms
        jsonb summary_json
        jsonb exclusions_json
        jsonb narrative_json
        timestamptz created_at
    }

    SELECTED_ALLOCATIONS {
        bigserial allocation_id PK
        text plan_id FK
        text creator_id FK
        int posts_allocated
        bigint allocated_spend_inr
        real expected_views_med
        real expected_eng_med
        real trend_multiplier
        text deterministic_rationale
    }

    PLAN_REVISIONS {
        bigserial revision_id PK
        text parent_plan_id FK
        text child_plan_id FK
        text user_instruction
        jsonb patch_json
        jsonb delta_json
        timestamptz created_at
    }

    EVALUATION_RESULTS {
        bigserial eval_id PK
        text eval_type "validation_check_4 | online_baseline"
        text dataset_name
        date cutoff_date
        bigint budget_inr
        text pricing_regime
        jsonb milp_metrics_json
        jsonb baseline_metrics_json
        jsonb lift_ci_json
        timestamptz run_at
    }
```

> Note: Count check — if including an optional `topic_catalog` table for FK normalization (`TOPIC_TRENDS` has composite unique key `(topic_slug, geo_code, week_start)`), keep `CREATORS.primary_topic_slug` aligned with `topic_catalog` or enforce via application/check rule during the Day-2 Alembic migration. The 12 entity boxes above + `topic_catalog` = **13 normalized tables**.

### Columns added in migration `0001`

| Table | Column(s) | Why |
| :--- | :--- | :--- |
| `creators` | `is_simulated`, `is_active`, `median_recent_views` | Keep simulated and real pools apart; Regime C pricing |
| `topic_trends` | `is_simulated` | Real data replaces demo rows |
| `campaigns` / `campaign_specs` | `parser_latency_ms`, `spec_json`, `parse_meta_json` | Return the full parsed spec; `budget_inr` is NULL until a follow-up is answered |
| `optimization_runs` | `root_plan_id`, `config_json`, `response_json`, `evidence_snapshot_json`, `evidence_expires_at` | Revisions reuse the root plan's evidence; retention applies to plans too |

---

## 2. Required Composite Indexes

```sql
-- Strictly causal lag queries & Validation Check 4 post-cutoff lookups
CREATE INDEX idx_posts_creator_published
  ON historical_posts (creator_id, published_at DESC);

-- Prevent duplicate weekly records & support fast as_of_date slicing
CREATE UNIQUE INDEX idx_trends_slug_geo_week
  ON topic_trends (topic_slug, geo_code, week_start);

-- Fast cached prediction lookup during ₹10L -> ₹6L revisions
CREATE INDEX idx_predictions_creator_cutoff
  ON prediction_records (creator_id, feature_cutoff_at DESC);

-- Fast plan hydration
CREATE INDEX idx_allocations_plan
  ON selected_allocations (plan_id);
```

---

## 3. Database-Level `CHECK` Constraints

1. `CHECK (budget_inr BETWEEN 50000 AND 50000000)` on `campaign_specs`
2. `CHECK (total_spend_inr <= budget_inr)` on `optimization_runs` (makes over-budget persistence structurally impossible)
3. `CHECK (pred_views_low <= pred_views_med AND pred_views_med <= pred_views_high)` (and same for `pred_eng_*`) on `prediction_records`
4. `CHECK (reliability_score BETWEEN 0.0 AND 1.0 AND brand_fit_score BETWEEN 0.0 AND 1.0)` on `audit_assessments`
5. `CHECK (posts_allocated BETWEEN 1 AND 5)` on `selected_allocations` (MILP caps at `K_max = 3`)

---

## 4. Privacy & 30-Day YouTube Retention Enforcement

- **Zero PII**: Never store creator emails, phone numbers, viewer usernames, or raw comment handles.
- **Pseudonymization**: Hash every external channel ID via `HMAC-SHA256(PSEUDONYM_SALT, platform_channel_id)` before DB insert; expose only pseudonymous IDs (`cr_in_001`, `cr_yn_0421`) and anonymized persona aliases in APIs and reports.
- **30-Day TTL Purge**: Stamp all YouTube API rows with `fetched_at` and `expires_at = fetched_at + INTERVAL '30 days'`. Expired creators are hidden from planning immediately, and plans built on expired evidence return HTTP 410. Run `make purge-yt` (`uv run python -m pipelines.compliance.purge_expired_youtube`) periodically to refresh or delete rows where `expires_at < NOW()`, upholding YouTube API Developer Policies Section III.E.4.
