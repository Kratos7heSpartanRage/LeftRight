.PHONY: help setup dev up down test lint migrate export-openapi gen-client eval-check4 purge-yt

help: ## Show available commands
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup: ## Install backend (uv) and frontend (npm) dependencies
	cd backend && uv sync
	cd frontend && npm install

dev: ## Run local stack via Docker Compose (Postgres + Backend + Frontend)
	docker compose up --build

up: ## Start Docker Compose services in detached mode
	docker compose up -d

down: ## Stop Docker Compose services
	docker compose down

migrate: ## Run Alembic database migrations to head
	cd backend && uv run alembic upgrade head

lint: ## Run backend (ruff, mypy) and frontend (tsc) checks
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app/schemas app/services/optimizer
	cd frontend && npx tsc --noEmit

test: ## Run backend pytest suite
	cd backend && uv run pytest

export-openapi: ## Export FastAPI OpenAPI 3.1 schema to docs/openapi.json
	cd backend && uv run python -c "import json; from app.main import app; open('../docs/openapi.json','w').write(json.dumps(app.openapi(), indent=2))"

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
