# Deployment Plan — Backend, Data and Operations

Owner: Member 2. Target: Neon Free (PostgreSQL) and one container on Google
Cloud Run that serves both the website and the API.

## 1. Status

| Part | State |
| :--- | :--- |
| 12 API operations (10 planned, plus progress streaming and the budget curve), 13-table schema, goal parser, Trend Scout, MILP, revisions, explanations | Built and tested |
| Container, Compose stack, CI, smoke test | Built |
| Neon and Cloud Run accounts and deploy | **Not done**: needs the team's accounts |
| Real Indian creators | Working locally (1,359 creators, trained model). The files are not in the repo and must reach the host privately (section 5) |
| Google Trends CSVs | 22 of 49 topics, weekly to 27 December 2026, in `data/trends_csv/`. None yet for home, food, fashion, travel, finance or parenting |
| Frontend calling the API | Built by Member 2; Member 3 to review |

Without the real data the app runs on 67 simulated creators with fixed predictions: **the trained model is not used**.
Every plan says so in `provenance_flags`. For judging, deploy with real data (section 5).

## 2. Release order

1. **Merge** with CI green, after Member 3 reviews the screens.
2. **Create Neon** and prepare the database (section 3).
3. **Deploy in mock mode** and run the smoke test (section 4). This gives a public URL early.
4. **Load real data and switch adapters** (section 5).
5. **Schedule retention** (section 6). Required before real YouTube data goes live.
6. **Tag `v1.0.0`** after the smoke test passes against the public URL.

## 3. Database (Neon)

Create a project on PostgreSQL 16+ (free, no card), in the region nearest the backend. Copy its connection string as it
is; the app converts it for both drivers and switches a pooled Neon address to the direct one. Then, from `backend/`:

```bash
uv run python scripts/setup_database.py                    # tables, topics, simulated creators, Google Trends
uv run python scripts/setup_database.py --real-creators    # the same, plus the YouTube corpus (33 MB in total)
```

The script asks for the address without showing it. It is safe to run again. Loading real creators replaces simulated
ones that share an id, so use a separate Neon database if you want both modes.

Migrations run as a separate step, never at container start, so two instances cannot race.

## 4. Backend (Cloud Run)

```bash
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
gcloud artifacts repositories create app --repository-format=docker --location=asia-south1
IMAGE=asia-south1-docker.pkg.dev/PROJECT/app/backend:$(git rev-parse --short HEAD)
gcloud auth configure-docker asia-south1-docker.pkg.dev
docker build -f backend/Dockerfile -t $IMAGE . && docker push $IMAGE   # includes the website

# Paste the value (it stays hidden) and press Enter. Repeat for GEMINI_API_KEY.
read -rs V && printf %s "$V" | gcloud secrets create DATABASE_URL --data-file=- ; unset V

gcloud run deploy backend --image=$IMAGE --region=asia-south1 --allow-unauthenticated \
  --memory=1Gi --cpu=1 --concurrency=20 --min-instances=0 --max-instances=2 --timeout=60 \
  --set-secrets=DATABASE_URL=DATABASE_URL:latest,GEMINI_API_KEY=GEMINI_API_KEY:latest \
  --set-env-vars=TRUST_PROXY_HEADERS=true

python backend/scripts/smoke.py https://YOUR-SERVICE-URL
```

- All of this runs in Cloud Shell in the browser, which already has `gcloud` and Docker. Google asks for a payment
  method when you create the account.
- Grant the service account `roles/secretmanager.secretAccessor`.
- `--max-instances=2` limits both cost and database connections (10 per instance). The rate limit is per
  instance, so the effective limit is up to twice `RATE_LIMIT_LLM_PER_MINUTE`.
- Use `--min-instances=1` during judging to avoid cold starts, then set it back.
- `DEMO_WORKSPACE_KEY` only deters casual use: a key shipped in browser code is public. The rate limit and a
  provider-side quota on the Gemini key are the real cost controls.
- **Rollback:** `gcloud run services update-traffic backend --to-revisions=PREVIOUS=100`.
- **Smaller free host:** on Render, choose New > Blueprint and pick this repo; it reads `render.yaml`. It runs simulated
  mode only (512 MB, a tenth of a CPU). Measured under those limits: 24 s to start, 4 to 5 s for a plan, 3 to 4 s for a
  revision. Render puts free services to sleep after 15 idle minutes and takes about a minute to wake them.
- **Hosting the website elsewhere** (such as Vercel) still works: build it with `VITE_API_BASE_URL` set to the API address
  and add the site's address to `CORS_ORIGINS`.

## 5. Real data

Needs from Member 1: `youtube_in_creators.parquet`, `youtube_in_posts.parquet`, `youtube_in_features.parquet` and
`youtube_in_lgbm_cqr_v1.0.joblib`. Share them privately. They are git-ignored because YouTube data must be
deleted or refreshed within 30 days.

```bash
make load-corpus      # brand-fit embeddings, creators, posts, YouTube topic velocity
make load-trends      # Wikimedia, plus Google Trends CSVs named <topic_slug>.csv
```

Set `WIKIMEDIA_USER_AGENT` to a real contact first. On Cloud Run, put the files in a private bucket with a 30-day
delete rule, mount it, and switch the adapters:

```bash
gcloud run services update backend --region=asia-south1 \
  --memory=2Gi \
  --add-volume=name=models,type=cloud-storage,bucket=BUCKET,readonly=true \
  --add-volume-mount=volume=models,mount-path=/models \
  --update-env-vars=INTEL_ADAPTER=local,AUDITOR_ADAPTER=local,DATA_DIR=/models,INTEL_ARTIFACT_PATH=/models/youtube_in_lgbm_cqr_v1.0.joblib,INTEL_ARTIFACT_SHA256=SHA256,AGENT_TIMEOUT_SECONDS=20
```

- **Always set `INTEL_ARTIFACT_SHA256`.** Loading a joblib file runs code, and LightGBM ≤ 4.7.0 has an unfixed
  memory-safety bug triggered by malicious models (CVE-2026-92786).
- The app warms up in the background at startup: it loads the model and fits the Auditor. A request that arrives
  before that finishes can be slow, hence the 20 s timeout. On Cloud Run add `--cpu-boost`, and use
  `--no-cpu-throttling` if warm-up stalls between requests.
- `/ready` counts only creators the current mode can use: demo ones with `INTEL_ADAPTER=mock`, real ones with `local`.
- **Brand fit uses MiniLM on CPU** (118 MB, Apache 2.0, pinned by checksum, no PyTorch). `make load-corpus` downloads
  it to `data/processed/minilm/` and writes `creator_embeddings.parquet`. Mount both with the other files. The model
  itself is not YouTube data, so exempt it from the bucket's 30-day delete rule. If either is missing, the Auditor
  falls back to word matching, which rejects nearly everyone at the 0.70 minimum.
- **Scores are calibrated:** a raw cosine of 0.35 maps to the 0.70 minimum (`COSINE_AT_MINIMUM` in
  `backend/app/adapters/embedder.py`). On 783 creators, the 15 best-scoring were in the product's category 90% of the
  time on 12 tuning briefs and 73% on 12 others, against 69% and 71% for word matching. So on new briefs the ranking
  gain is small; the main gain is a usable minimum score. Both brief sets informed the 0.35, and the category is only
  the search that found the creator, so treat this as a rough check. Member 3 should review the value.
- **The pool holds 12 kinds of creator** (1,359 active on 31 Dec 2026, 78 to 141 of each). Other kinds than the one the
  brief calls for need a fit of 0.80 instead of 0.70. On 9 briefs not used for tuning, the right kind rose from 64% to
  86% of the creators that fit. When the brief names no known product, the closest kind is used and the plan says so.
  That guess was right for 51 of 61 products the word list had not seen; a Gemini key reads the brief instead of guessing.
- Give the service 2 GiB: with both local adapters it used about 910 MiB. On a 16-thread laptop, after warm-up, a new plan
  takes about 2 to 3 s with 1,359 creators, a revision under 1 s and the first budget curve about 1 s. Limited to one CPU and
  2 GiB on the same laptop: 11 s to warm up, 2 s for a plan, 0.5 s for a revision. Cloud Run CPUs may be slower, so keep
  `AGENT_TIMEOUT_SECONDS=20`.
- The loader marks non-Indian channels, and those with no collected post in 90 days, as inactive. They inform trends
  but are never recommended. The collector labels channels with no stated country as `IN` (192 of 802 on
  30 Dec 2026), so check those by hand.
- To collect or refresh the corpus (about 6,000 of the 10,000 daily units, 4 minutes), run this from `backend/`:
  `uv run python -m pipelines.etl.youtube_api_collect --discover --recent-uploads --target-creators 1000
  --max-posts-per-creator 100 --max-quota 7000 --out-dir ../data/processed`. Then rebuild features, retrain and run
  `make load-corpus`. The loader removes creators from the previous collection.
- To add kinds without collecting everyone again, pass `--append --verticals home_interior ...`. Existing creators keep
  their ids and their own 30-day expiry, so the oldest rows still decide when the next refresh is due.

## 6. Operations

| Job | Schedule | Command |
| :--- | :--- | :--- |
| YouTube retention (Sec III.E.4) | Daily | `python -m pipelines.compliance.purge_expired_youtube` (`--dry-run` to preview) |
| Trend refresh | Weekly, Tuesday | `python -m pipelines.etl.wikimedia_trends` |
| Google Trends refresh | Every 2 weeks, by hand | Export the CSVs again, then `python -m pipelines.etl.gtrends_csv_load`. Once they are more than 3 weeks behind Wikimedia, forecasts ignore them |
| Corpus refresh | Before day 30 | Member 1's collector, then `python -m pipelines.etl.load_corpus` |

Run these as Cloud Run Jobs from the same image, triggered by Cloud Scheduler, with `DATABASE_URL` set.

- **Probes:** `/health` checks the process only. `/ready` checks the database and that creators are loaded.
- **Alerts:** any 5xx; `agent_failed`, `invalid_agent_payload` or `llm_attempt_failed` in the logs. Every error
  response carries a `request_id` that matches the logs.

| Failure | What users see |
| :--- | :--- |
| Gemini down or out of quota | Deterministic parser and template narrative |
| Intel or Auditor down | Cached evidence, listed in `degraded_agents`; 503 if there is none |
| Database asleep or down | 503 `DATABASE_UNAVAILABLE`; retry |
| No feasible plan | 422 with a diagnosis and up to three fixes that have been re-solved |

## 7. Reproduce Check 4

Downloads about 4 GB of public YouNiverse data (CC BY 4.0). `PSEUDONYM_SALT` can be any random value; it changes
hashes, not results.

```bash
cd backend
uv run python -m pipelines.etl.youniverse_subset --max-posts 250000 --out-dir ../data/processed
uv run python -m pipelines.etl.build_causal_features --data-dir ../data/processed
uv run python -m ml.influencer_intel.train_cqr --data-dir ../data/processed \
  --artifact-dir ../ml/influencer_intel/artifacts --eval-out /tmp/check3.json
cd .. && make eval-check4
```

`--eval-out` points elsewhere so Member 1's committed Check 3 results are not overwritten.

## 8. Not in scope for this release

User accounts and tenant isolation, real creator quotes, Instagram, and automated retraining. Plan IDs are
unguessable, but anyone holding one can read that plan, so do not enter confidential briefs.
