"""Shared fixtures. Integration tests get one throwaway database per xdist worker."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

# Tests must be hermetic: a developer's .env must not trigger paid LLM calls.
for _key in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "DEMO_WORKSPACE_KEY"):
    os.environ[_key] = "your_unset" if _key == "GEMINI_API_KEY" else ""
os.environ.update(APP_ENV="test", INTEL_ADAPTER="mock", AUDITOR_ADAPTER="mock")
os.environ["RATE_LIMIT_LLM_PER_MINUTE"] = "10000"


@pytest.fixture(scope="session")
def database() -> Iterator[None]:
    from alembic.config import Config

    from alembic import command
    from app.core import config, db

    base = config.Settings()
    worker = os.environ.get("PYTEST_XDIST_WORKER", "main")
    name = f"sir_test_{worker}_{os.getpid()}"
    admin = create_engine(
        make_url(base.database_url_sync).set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 5},
    )
    try:
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    except OperationalError:
        if os.environ.get("CI"):
            raise
        pytest.skip("PostgreSQL is not reachable; set DATABASE_URL and DATABASE_URL_SYNC")

    old = {k: os.environ.get(k) for k in ("DATABASE_URL", "DATABASE_URL_SYNC")}
    for key, url in (
        ("DATABASE_URL", base.database_url),
        ("DATABASE_URL_SYNC", base.database_url_sync),
    ):
        os.environ[key] = make_url(url).set(database=name).render_as_string(hide_password=False)
    caches = (config.get_settings, db.get_engine, db.get_sessionmaker)
    for c in caches:
        c.cache_clear()
    command.upgrade(Config("alembic.ini"), "head")
    from app import seed

    seed.main()
    yield
    for k, v in old.items():
        os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
    for c in caches:
        c.cache_clear()
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
async def client(database: None) -> AsyncIterator:
    import httpx

    from app.core import db
    from app.main import create_app

    app = create_app()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        c.app = app
        yield c
    await db.get_engine().dispose()  # Each test has its own event loop.
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()
