# Build from the repository root: docker build -f backend/Dockerfile .
FROM ghcr.io/astral-sh/uv:0.11.6 AS uv

FROM node:22-alpine AS site
WORKDIR /site
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
# Empty: the site calls the API on the address it was loaded from.
ENV VITE_API_BASE_URL=
RUN npm run build

FROM python:3.12-slim AS deps
COPY --from=uv /uv /bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /srv/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim
# LightGBM needs the OpenMP runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --no-create-home app
ENV PATH=/srv/backend/.venv/bin:$PATH PYTHONPATH=/srv/backend:/srv PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 APP_ENV=production PORT=8080 OMP_NUM_THREADS=1 \
    SITE_DIR=/srv/site
WORKDIR /srv/backend
COPY --from=deps /srv/backend/.venv .venv
COPY backend/alembic.ini ./
COPY backend/alembic alembic
COPY backend/app app
COPY ml /srv/ml
COPY pipelines /srv/pipelines
COPY evaluation /srv/evaluation
COPY --from=site /site/dist /srv/site
USER app
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --no-access-log"]
