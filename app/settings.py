from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_model: str = "anthropic/claude-sonnet-4-5-20250929"
    eval_judge_model: str = "anthropic/claude-sonnet-4-5-20250929"
    plan_cache_dir: str = ".cache/plans"
    # When set (e.g. by docker-compose), plans are cached in Postgres instead of
    # the local filesystem — see app/core/caching.py: get_default_cache().
    database_url: str | None = None


settings = Settings()
