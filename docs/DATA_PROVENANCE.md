# Data Provenance, Compliance & ETL Pipeline

Every dataset used in **LeftRight** is legal, publicly accessible, properly attributed, and evaluated for temporal look-ahead leakage.

---

## 1. Approved Data Sources

| Source | Platform | Records & Time Window | License / Terms | Project Role |
| :--- | :--- | :--- | :--- | :--- |
| **YouNiverse v1.1** (EPFL, Zenodo `4650046` / HF `matcav/youniverse`) | YouTube | 136,470 EN channels; 18.87M weekly subscriber rows (Jan 2015–Sep 2019); 72.9M videos (May 2005–Nov 2019); `df_channels_en` + `df_timeseries_en` = 577 MB compressed | **CC BY 4.0** (attribution required) | **Influencer Intel (M1)** leakage-free training & Checks 1–3; **Auditor (M3)** peer baselines; **Check 4 (M2)** backtest |
| **YouTube Data API v3** (Official) | YouTube (Long-form & Shorts) | 200–300 public Indian creators × 80–120 posts = 20K–30K posts (~800–1,500 units = 8%–15% of 10,000 daily general pool) | YouTube API ToS & Sec III.E.4 (**30-day refresh/delete TTL**; no scraping) | Live Indian consumer-brand demo corpus across M1, M2, M3 |
| **Wikimedia Analytics Pageviews API** | Wikipedia (`en.wikipedia`) | Daily human pageviews (`agent=user`), Jul 2015–yesterday | **CC0 1.0 Public Domain** (requires compliant `User-Agent` contact header) | **Trend Scout (M2)** live weekly attention series |
| **Google Trends UI CSV (`geo=IN`)** | Google Search (India) | Manual CSV export for 22 curated Indian consumer topics (53 weekly points each, to 27 December 2026) | Google ToS (reusable with attribution: *Data source: Google Trends*) | **Trend Scout (M2)** primary India-localized search demand (`pytrends` banned — archived Apr 2025) |
| **BigQuery Public Google Trends** *(STRETCH)* | Google Search | `bigquery-public-data.google_trends` (verify `country_code='IN'` first) | Google Public Dataset / Free Sandbox (1 TiB/mo, no card) | Optional macro breakout badges |

---

## 2. Evaluated & Rejected Sources

| Candidate | Why Rejected / Deferred |
| :--- | :--- |
| **Kaggle `rsrishav/youtube-trending-video-dataset`** | Severe survivorship bias (only videos that already trended), missing subscriber counts, and YouTube retired its Trending page in July 2025 |
| **Kim et al. Instagram Dataset (WWW 2020)** | Predates Reels, 37 GB externally hosted JSON without verified commercial licensing, lacks weekly follower history |
| **Instagram Graph API `business_discovery`** | Deferred past 15-day window (requires Meta Business Portfolio + App Review; returns current snapshot only; view_count merged FB cross-posts in Apr 2026) |
| **TikTok-10M (Hugging Face)** | US-only Spring 2025 trending bias, `license: other`, TikTok unavailable in India |
| **`pytrends` library** | Archived April 17, 2025 — returns HTTP 429; **do not use** |

---

## 3. Temporal Leakage Audit & Mitigation Protocol

1. **Follower-Count Leakage**:
   - On **YouNiverse v1.1**: Join every video in `yt_metadata_en` to `df_timeseries_en` at the **strictly preceding week** (`week < upload_week`) to get true `subs_at_publish`, trailing 4-week `delta_subs`, and upload activity.
   - On **live YouTube API v3**: `channels.list` returns *today's* `subscriberCount` only. **Exclude current `subscriberCount` from temporal evaluation splits**; use strictly causal post-lag features (rolling median/IQR of views, likes, comments, cadence where `published_at < t_post`), and **disclose this honestly** in the 5-page PDF report (explicitly required by Official PDF p. 7).
2. **Right-Censoring (Post-Maturity) Leakage**:
   - Exclude posts published **fewer than 21 days** before crawl/ingestion from supervised targets and evaluation windows so views stabilize.
3. **Preprocessing Leakage**:
   - Fit all scalers, topic embeddings, Isolation Forest thresholds, and MAPIE conformal calibration quantiles **strictly on train/calibration splits predating the temporal cutoff**.

---

## 4. Four-Stage ETL Pipeline (`pipelines/etl/`)

Run as reproducible CLI scripts via `uv run`:

1. **Extract**:
   - `youniverse_subset.py` — Stream-filter YouNiverse into compressed Parquet (~800–1,500 active creators, 150K–250K posts).
   - `youtube_api_collect.py` — `channels.list` (6 units) → `playlistItems.list` on `UU...` uploads (~400–900 units) → batched `videos.list` at 50 IDs/call (~400–600 units).
   - `wikimedia_trends.py` — Fetch daily human pageviews with compliant `User-Agent` header (`≤3` concurrent).
   - `gtrends_csv_load.py` — Load attributed `geo=IN` CSV exports from `data/trends_csv/`.
2. **Pseudonymize & Stamp TTL**:
   - Replace raw channel IDs and public handles with salted `HMAC-SHA256` hashes and pseudonymous IDs (`cr_in_001`, `cr_yn_0421`).
   - Stamp YouTube API records with `fetched_at` and `expires_at = fetched_at + INTERVAL '30 days'`.
3. **Transform & Join Causal Features**:
   - Normalize timestamps to UTC; separate Shorts (`duration_sec <= 60`) vs. Long-form (isolating YouTube's March 2025 Shorts view-count definition change); assign canonical `topic_slug` tags; compute strictly causal lagged rolling metrics.
4. **Load**:
   - Bulk-upsert idempotently into PostgreSQL (`creators`, `historical_posts`, `topic_trends`) with row-count verification logs.

**Compliance Purge**: `pipelines/compliance/purge_expired_youtube.py` (`make purge-yt`) refreshes or deletes YouTube API rows where `expires_at < NOW()`.
