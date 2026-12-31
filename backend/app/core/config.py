"""Typed runtime configuration (environment variables / .env)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
AdapterMode = Literal["mock", "local", "http"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), extra="ignore", env_ignore_empty=True
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/spend_it_right"
    database_url_sync: str = "postgresql+psycopg://postgres:postgres@localhost:5432/spend_it_right"

    intel_adapter: AdapterMode = "mock"
    intel_http_url: str = "http://localhost:8001"
    auditor_adapter: AdapterMode = "mock"
    auditor_http_url: str = "http://localhost:8002"
    agent_timeout_seconds: float = 5.0

    # Local-adapter artifacts. Mounted (never committed) because of the YouTube 30-day TTL.
    data_dir: Path = REPO_ROOT / "data" / "processed"
    intel_artifact_path: Path = (
        REPO_ROOT / "ml/influencer_intel/artifacts/youtube_in_lgbm_cqr_v1.0.joblib"
    )
    # Unpickling runs code, so production should pin the reviewed artifact.
    intel_artifact_sha256: str | None = None
    evaluation_dir: Path = REPO_ROOT / "evaluation"

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-helium"
    gemini_timeout_seconds: float = 8.0
    anthropic_api_key: SecretStr | None = None
    anthropic_fallback_model: str = "claude-sonnet-5-6"

    demo_workspace_key: SecretStr | None = None
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_llm_per_minute: int = 20
    trust_proxy_headers: bool = False

    @model_validator(mode="after")
    def _drop_placeholder_keys(self) -> Settings:
        key = self.gemini_api_key
        if key and key.get_secret_value().startswith("your_"):
            self.gemini_api_key = None
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
