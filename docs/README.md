# Documentation Index (`docs/`)

All engineering specifications, architecture diagrams, contracts, data provenance rules, validation plans, and member guides for **Spend It Right (EnCode 2027 · IIT Guwahati × Live2.ai)** are organized here.

---

## Start Here (By Role)

- **Member 1 (Influencer Intel · Data ETL · Checks 1–3 · 5-Page PDF)**: Start with [MEMBER_1_GUIDE.md](MEMBER_1_GUIDE.md), then read [DATA_PROVENANCE.md](DATA_PROVENANCE.md), [VALIDATION_PLAN.md](VALIDATION_PLAN.md), and Contract A in [API_CONTRACTS.md](API_CONTRACTS.md).
- **Member 2 (Trend Scout · Core Backend · Goal Parser · HiGHS MILP · Check 4 · CI)**: Start with [MEMBER_2_GUIDE.md](MEMBER_2_GUIDE.md), then read [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md), [MATHEMATICAL_SPECS.md](MATHEMATICAL_SPECS.md), and [API_CONTRACTS.md](API_CONTRACTS.md).
- **Member 3 (Campaign Auditor · AI-Native Frontend · Grounded Narrator · Live Demo & Video)**: Start with [MEMBER_3_GUIDE.md](MEMBER_3_GUIDE.md), then read [ARCHITECTURE.md](ARCHITECTURE.md), Contract B in [API_CONTRACTS.md](API_CONTRACTS.md), and [DEMO_SCRIPT.md](DEMO_SCRIPT.md).

---

## Complete Document Map

| File | Scope | Primary Owner |
| :--- | :--- | :--- |
| [REQUIREMENTS_CHECKLIST.md](REQUIREMENTS_CHECKLIST.md) | Official 9-page Problem Statement verification (resolves all 4 previously unverified items, incl. Check 2 LLM baseline) | All |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Modular monolith design, Mermaid system/sequence/data-flow diagrams, numerical firewall, disagreement resolution, error handling | M2 + M3 |
| [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) | 13-table PostgreSQL ER diagram, composite indexes, 5 CHECK constraints, HMAC pseudonymization, 30-day YouTube TTL | M2 |
| [API_CONTRACTS.md](API_CONTRACTS.md) | All 10 `/api/v1` endpoints, Contract A (`Intel`), Contract B (`Auditor`), JSON examples, RFC 7807 error matrix | M2 (+ M1, M3) |
| [MATHEMATICAL_SPECS.md](MATHEMATICAL_SPECS.md) | Goal Parser pipeline, Trend Scout Damped Holt + bootstrap PI, Pricing Regimes A/B/C, HiGHS MILP + worked 12-creator example | M2 |
| [DATA_PROVENANCE.md](DATA_PROVENANCE.md) | Legal datasets, rejected sources, temporal leakage protocol, 4-stage ETL pipeline, YouTube Policy Sec III.E.4 | M1 + M2 |
| [VALIDATION_PLAN.md](VALIDATION_PLAN.md) | Official Checks 1–4, Check 4 rolling-origin 3-regime backtest, metrics, paired bootstrap CIs, non-causal disclaimer | M1 + M2 |
| [EXECUTION_PLAN.md](EXECUTION_PLAN.md) | 15-day plan, phase gates M0–M13, Hours 0–48 launch, MUST HAVE vs. STRETCH, Risk Register (16 risks), AI coding & Git workflow | All |
| [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | 120-second demo video storyline (unclear goal → confident decision) & 5-page PDF report structure | M3 + M1 |
| [MEMBER_1_GUIDE.md](MEMBER_1_GUIDE.md) | Standalone execution guide for Member 1 | M1 |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Production plan: Neon + Cloud Run setup, real-data loading, retention jobs, rollback, Check 4 reproduction | M2 |
| [MEMBER_2_GUIDE.md](MEMBER_2_GUIDE.md) | Standalone execution guide for Member 2 | M2 |
| [MEMBER_3_GUIDE.md](MEMBER_3_GUIDE.md) | Standalone execution guide for Member 3 | M3 |

---

## Generated Artifacts (Created During Day 2+)

- `docs/openapi.json` — Exported from FastAPI via `make export-openapi` (Day 2 Contract Freeze; do not hand-edit).
- `docs/report_src/` — Source files (LaTeX/Typst/Markdown + charts) for the 5-page technical PDF report (Member 1 lead).
