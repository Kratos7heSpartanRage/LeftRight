# LeftRight — EnCode 2027 (IIT Guwahati × Live2.ai)

> **AI-Native Influencer Marketing Campaign Planning Platform**  
> Turn a plain-language campaign goal and budget (e.g., ₹10,00,000 → live adaptation to ₹6,00,000) into an optimal, auditable, risk-adjusted creator spending plan backed by three coordinated AI agents and exact integer optimization.

---

## Documentation Hub

All specifications, architecture diagrams, contracts, data provenance rules, validation methodology, and per-member execution guides live cleanly in [`docs/`](docs/README.md):

| Document | Purpose |
| :--- | :--- |
| [docs/README.md](docs/README.md) | Navigation index for the entire `docs/` directory |
| [docs/REQUIREMENTS_CHECKLIST.md](docs/REQUIREMENTS_CHECKLIST.md) | Official 9-page Problem Statement checklist (100% verified, Checks 1–4, rubric) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Modular monolith design, Mermaid diagrams, numerical firewall, disagreement & error handling |
| [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) | 13-table PostgreSQL ER diagram, indexes, CHECK constraints, privacy & 30-day TTL |
| [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md) | 10 `/api/v1` endpoints, Agent Contracts A & B, JSON payloads, RFC 7807 errors |
| [docs/MATHEMATICAL_SPECS.md](docs/MATHEMATICAL_SPECS.md) | Goal Parser rules, Damped Holt Trend Scout, Pricing Regimes A/B/C, HiGHS MILP + worked example |
| [docs/DATA_PROVENANCE.md](docs/DATA_PROVENANCE.md) | Dual-provenance legal datasets, rejected sources, temporal leakage & 4-stage ETL |
| [docs/VALIDATION_PLAN.md](docs/VALIDATION_PLAN.md) | Official Validation Checks 1–4 (incl. LLM baseline in Check 2) & non-causal disclaimer |
| [docs/EXECUTION_PLAN.md](docs/EXECUTION_PLAN.md) | 15-day plan, phase gates, Hours 0–48 launch, Risk Register, AI coding & Git workflow |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | 120-second demo video storyline & 5-page technical PDF report outline |
| [docs/MEMBER_1_GUIDE.md](docs/MEMBER_1_GUIDE.md) | **Member 1**: Influencer Intel + Data/Anonymization ETL + Checks 1–3 + 5-Page PDF |
| [docs/MEMBER_2_GUIDE.md](docs/MEMBER_2_GUIDE.md) | **Member 2**: Trend Scout + Core Backend + Goal Parser + MILP + Check 4 + CI |
| [docs/MEMBER_3_GUIDE.md](docs/MEMBER_3_GUIDE.md) | **Member 3**: Campaign Auditor + AI-Native Frontend + Grounded Narrator + Demo Video |

---

## Team Ownership at a Glance

| Member | AI Agent Owned | Full-Stack Ownership | Validation Check | Deliverable Lead |
| :--- | :--- | :--- | :--- | :--- |
| **Member 1** | **Influencer Intel** (LightGBM + MAPIE CQR) | Data/Anonymization Pipeline + Model API | Checks 1–3 (Split, Baselines incl. LLM, 80% Coverage) | 5-Page PDF Report |
| **Member 2** | **Trend Scout** (Damped Holt + Bootstrap PI) | Core Backend + Goal Parser + HiGHS MILP Optimizer | Check 4 (Plan Backtest vs. Top-Followed) | CI & Reproducibility |
| **Member 3** | **Campaign Auditor** (Isolation Forest + MiniLM Brand Fit) | AI-Native Frontend + Grounded LLM Narrator | End-to-End Pushback & UX Testing | Repo Bootstrap, Live Prototype & 2-Min Video |

---

## Architecture Snapshot

```mermaid
flowchart LR
    UI["React 19 + Vite SPA (M3)"] <-->|"OpenAPI TS Client"| API["FastAPI Modular Monolith (M2)"]
    API --> GP["Goal Parser (LLM + INR Regex)"]
    API --> TS["Trend Scout (Damped Holt)"]
    API --> II["Influencer Intel Port (M1)"]
    API --> CA["Campaign Auditor Port (M3)"]
    GP & TS & II & CA --> MILP["HiGHS MILP Optimizer (M2)"]
    MILP --> EV["Deterministic Evidence Trace"]
    EV --> NAR["Grounded Narrator (M3)"]
    NAR --> UI
    API <--> DB[("PostgreSQL 16+ / Neon")]
```

---

## Quickstart

```bash
docker compose up --build     # Postgres 16, migrations + seed, FastAPI, Vite dev server
```

Open <http://localhost:8000> for the app (<http://localhost:5173> reloads on code changes). API docs: <http://localhost:8000/docs>. No keys are needed: without them the goal parser and narrator use
their deterministic fallbacks, and creators are simulated. Copy `.env.example` to `.env` to add keys. If a
port is taken, set `POSTGRES_HOST_PORT` or `BACKEND_HOST_PORT`.

Production setup, real-data loading and Check 4 reproduction: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

Run `make help` to see all available commands (`setup`, `migrate`, `lint`, `test`, `export-openapi`, `gen-client`, `eval-check4`, `purge-yt`).

---

## Ethics, Privacy & Scientific Scope

- **Public & Permitted Sources Only**: No scraping or ToS bypasses; YouNiverse v1.1 (CC BY 4.0), official YouTube Data API v3 (30-day TTL purge), Wikimedia Pageviews API (CC0), and attributed Google Trends India CSV exports.
- **Pseudonymized Creators**: Raw handles/channel IDs are hashed with salted HMAC-SHA256 and pseudonymized (e.g., `cr_in_001`) in all submitted artifacts, APIs, and reports. Creators are never contacted.
- **Non-Accusatory Auditing**: Statistical anomaly indicators flag metrics for manual review — never accusations of fraud or bot purchasing.
- **Honest Non-Causal Scope**: Validation Check 4 is a historical observational backtest on subsequent organic posts; it measures allocation efficiency, not causal advertising ROI or sales lift. Simulated prices and worked examples are explicitly labeled.
