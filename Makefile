.PHONY: help setup dev up down test lint migrate seed load-corpus load-trends export-openapi gen-client eval-check4 purge-yt

help: ## Show available commands
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup: ## Install backend (uv) and frontend (npm) dependencies
	cd backend && uv sync
	cd frontend && npm install

dev: ## Run local stack via Docker Compose (Postgres + Backend + Frontend)
	docker compose up --build

up: ## Start Docker Compose services in detached mode
	docker compose up -d --build

down: ## Stop Docker Compose services
	docker compose down

migrate: ## Run Alembic database migrations to head
	cd backend && uv run alembic upgrade head

seed: ## Seed topic catalog, simulated creators and demo trends (idempotent)
	cd backend && uv run python -m app.seed

load-corpus: ## Embed creators, then load data/processed/youtube_in_*.parquet into PostgreSQL
	cd backend && uv run python -m pipelines.etl.embed_creators
	cd backend && uv run python -m pipelines.etl.load_corpus

load-trends: ## Load Wikimedia pageviews (and Google Trends CSVs when present)
	cd backend && uv run python -m pipelines.etl.wikimedia_trends
	@if ls data/trends_csv/*.csv >/dev/null 2>&1; then cd backend && uv run python -m pipelines.etl.gtrends_csv_load; fi

lint: ## Run backend (ruff, mypy) and frontend (tsc) checks
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app
	cd frontend && npx tsc --noEmit

test: ## Run backend pytest suite
	cd backend && uv run pytest -n auto

export-openapi: ## Export FastAPI OpenAPI 3.1 schema to docs/openapi.json
	cd backend && uv run python -c "import json; from app.main import app; print(json.dumps(app.openapi(), indent=2))" > ../docs/openapi.json

gen-client: ## Generate typed TypeScript API client from docs/openapi.json
	cd frontend && npx openapi-typescript ../docs/openapi.json -o src/api/generated/schema.d.ts

eval-check4: ## Run reproducible Validation Check 4 rolling-origin backtest
	cd backend && uv run python -m app.services.evaluation.backtest \
		--dataset youniverse \
		--cutoffs 2018-10-01,2019-01-01,2019-04-01,2019-07-01 \
		--budgets 1000000,600000 \
		--regimes A,B,C \
		--seed 42 \
		--out ../evaluation/validation_check_4.json

purge-yt: ## Purge YouTube API cache records older than 30 days (Sec III.E.4 compliance)
	cd backend && uv run python -m pipelines.compliance.purge_expired_youtube
