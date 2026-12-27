# Member 1 Guide — Influencer Intel, Data/Anonymization ETL & 5-Page PDF Report

> **Quick Summary**: You own **Agent 1 (Influencer Intel)**, the **real-data + pseudonymization ETL pipeline**, **Validation Checks 1–3** (critical: Check 2 requires **two** baselines including an LLM guessing baseline!), and the **5-Page Technical PDF Report**.

---

## 1. Your Ownership & Directories

- `ml/influencer_intel/` — Training, MAPIE CQR calibration, Checks 1–3 scripts, model card JSON
- `pipelines/etl/youniverse_subset.py` — Stream-filtered YouNiverse v1.1 Parquet extractor
- `pipelines/etl/youtube_api_collect.py` — Official YouTube Data API v3 collector (200–300 public Indian creators)
- `evaluation/` (Checks 1–3 frozen JSONs & plots; shared with M2 for Check 4)
- `docs/report_src/` — Source & assets for the **5-page technical PDF report**

**Cross-team interfaces**:
- Implement **Contract A** (`POST /api/v1/agents/intel/predict`) defined in [API_CONTRACTS.md](API_CONTRACTS.md).
- Provide `IntelLocalAdapter` matching M2's `Protocol` port in `backend/app/adapters/ports.py` (in-process default; optional HTTP adapter supported).
- Share anonymized Indian YouTube Parquet with Member 3 early (Day 2–3) so M3 can build Campaign Auditor features & MiniLM embeddings.

---

## 2. Core Technical Specifications

### Data & Anonymization Pipeline
1. **YouNiverse v1.1 (CC BY 4.0)** — Download via Zenodo (`4650046`) or Hugging Face mirror (`matcav/youniverse`). Stream-filter `df_channels_en`, `df_timeseries_en` (577 MB compressed), and targeted slices of `yt_metadata_en` (~800–1,500 active creators, 150K–250K posts).
2. **YouTube Data API v3 (Official)** — Curate 200–300 public Indian creators across Skincare/Beauty, Campus Lifestyle, Fitness, Men's Grooming, Comedy, and Tech (~800–1,500 quota units = 8%–15% of 10,000 daily general pool). Collect via `channels.list` → `playlistItems.list` (`UU...` upload playlist) → batched `videos.list` (50 IDs/call).
3. **Pseudonymization & TTL**: Hash raw channel IDs with salted `HMAC-SHA256(PSEUDONYM_SALT, id)` into `cr_in_001` / `cr_yn_0421`. Stamp YouTube API rows with `fetched_at` and `expires_at = fetched_at + 30 days`. **Never commit raw handles or `.parquet`/`.tsv.gz` dumps.**
4. **Leakage Hygiene**:
   - YouNiverse: join `yt_metadata_en` to `df_timeseries_en` strictly where `week < upload_week` for true `subs_at_publish` and trailing 4-week `delta_subs`.
   - Live YouTube API: exclude current `subscriberCount` from temporal evaluation splits; use strictly causal post-lag rolling stats (`published_at < t_post`).
   - Drop posts `<21 days` old at crawl time (right-censoring protection).
   - Separate Shorts (`duration_sec <= 60`) vs. Long-form.

### Influencer Intel Model
- **Target**: `log1p(views)` and `log1p(engagement = likes + comments)`, back-transformed via `expm1`.
- **Model**: `LightGBM` Quantile Regressor (`α = 0.10, 0.50, 0.90`) wrapped in **MAPIE Conformalized Quantile Regression (CQR)** on a strict temporal calibration split to emit calibrated **80% intervals** `[P10, P50, P90]`.
- **Enforce**: `0 <= low <= med <= high`, `pred_eng_med <= pred_views_med`, `uncertainty_score = (high - low) / max(med, 1)`.
- **Explainability**: Export `top_feature_drivers` (top 2–3 SHAP/feature contributors) and `sample_posts_used` (`<5` triggers cold-start caution badge in UI).

### Validation Checks 1–3 (CRITICAL — Check Official PDF p. 7!)
- **Check 1 (Temporal Split)**: Train on older posts, test on newer ones. Report Log-MAE, MAE, RMSE, Spearman rank correlation. Explicitly disclose current `subscriberCount` omission on YouTube API data.
- **Check 2 (TWO Required Baselines)**:
  1. **Creator's own recent average/median** (strictly pre-post).
  2. **LLM guessing baseline**: Prompt `gemini-helium` using the **exact same pre-post metadata** (no future leaks!) to guess views & engagement; score head-to-head on the exact same test slice (document sample size & seed honestly).
- **Check 3 (Confidence Calibration)**: Measure empirical coverage (**PICP**) of your 80% `[P10, P90]` interval — target ≈ **80%**. Report interval width and coverage breakdown by tier/format, **honestly calling out failure slices**.

---

## 3. Your First 48 Hours & Key Milestones

- **Hours 0–4**: Fork repo, configure GCP + enable YouTube Data API v3, start YouNiverse download.
- **Hours 4–12**: Run `youtube_api_collect.py` (200–300 Indian creators), pseudonymize & verify 20K–30K posts.
- **Hours 12–24**: Build causal lag-feature ETL on YouNiverse (`week < upload_week`); write leakage unit assertions.
- **Hours 24–48**: Train baseline LightGBM median model; record initial Check 1 metrics.
- **Day 5**: Finish LightGBM Quantile + MAPIE CQR (Check 3).
- **Day 6**: Run **Check 2 (recent-avg + LLM baseline!)** and package `IntelLocalAdapter`.
- **Day 7–8**: Freeze `lgbm_cqr_v1.0` + model card; merge adapter & pass CI contract tests.
- **Day 9–10**: Finalize Checks 1–3 charts/JSONs; run secondary Check 4 sanity check on Indian YT; draft PDF pp. 1–3.
- **Day 11–14**: Complete **≤5-page PDF** (see [DEMO_SCRIPT.md](DEMO_SCRIPT.md)), cross-audit every number vs. `evaluation/*.json`, verify zero raw handles.

---

## 4. Done Checklist for Member 1

- [ ] `youniverse_subset.py` & `youtube_api_collect.py` reproducible with HMAC-SHA256 pseudonymization & 30-day TTL
- [ ] Leakage assertions pass (`published_at < cutoff`, `week < upload_week`, 21-day maturity filter)
- [ ] `lgbm_cqr_v1.0` produces valid `[P10, P50, P90]` intervals + `top_feature_drivers` + `sample_posts_used`
- [ ] Checks 1, 2 (**both** recent-avg **and** LLM baselines!), and 3 JSONs committed to `evaluation/`
- [ ] `IntelLocalAdapter` integrated with zero mocks on Day 8
- [ ] Final PDF strictly **≤ 5 pages**, zero raw creator handles, non-causal disclaimer included
