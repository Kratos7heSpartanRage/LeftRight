"""One database address, in any common form, must configure both drivers."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.core import config
from app.core.config import Settings, postgres_url

NEON = (
    "postgresql://owner:p%40ss%2Fw@ep-cool-sun-123-pooler.ap-southeast-1.aws.neon.tech/neondb"
    "?sslmode=require&channel_binding=require"
)


def test_a_copied_neon_address_configures_both_drivers(monkeypatch):
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.delenv("DATABASE_URL_SYNC", raising=False)
    monkeypatch.setenv("DATABASE_URL", NEON)
    settings = Settings()
    app_url, jobs_url = make_url(settings.database_url), make_url(settings.database_url_sync)

    assert app_url.drivername == "postgresql+asyncpg"
    assert dict(app_url.query) == {"ssl": "require"}
    assert jobs_url.drivername == "postgresql+psycopg"
    assert jobs_url.query["sslmode"] == "require"
    for url in (app_url, jobs_url):
        assert url.host == "ep-cool-sun-123.ap-southeast-1.aws.neon.tech"
        assert url.password == "p@ss/w"


def test_a_separate_jobs_address_is_kept():
    settings = Settings(
        database_url="postgresql+asyncpg://a:b@app/d", database_url_sync="postgresql://a:b@jobs/d"
    )
    assert make_url(settings.database_url).host == "app"
    assert make_url(settings.database_url_sync).host == "jobs"


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+asyncpg"])
def test_every_common_scheme_is_accepted_and_stable(scheme):
    once = postgres_url(f"{scheme}://u:p@h:5433/d?ssl=require", "asyncpg")
    assert once == "postgresql+asyncpg://u:p@h:5433/d?ssl=require"
    assert postgres_url(once, "asyncpg") == once


def test_site_and_api_share_one_address(tmp_path, monkeypatch):
    from app.main import create_app

    (tmp_path / "index.html").write_text('<div id="root"></div>', encoding="utf-8")
    monkeypatch.setenv("SITE_DIR", str(tmp_path))
    config.get_settings.cache_clear()
    try:
        client = TestClient(create_app())
    finally:
        config.get_settings.cache_clear()
    assert 'id="root"' in client.get("/").text
    assert client.get("/health").json() == {"status": "ok"}
    missing = client.get("/api/v1/nope")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert client.get("/../config.py").status_code == 404
