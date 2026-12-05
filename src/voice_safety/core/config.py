from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Yubi Voice Safety"
    environment: str = "development"
    log_level: str = "INFO"

    database_url: str = "sqlite:///./voice_safety.db"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # When true, audits run in-process (tests, local demo, LLM-less CI).
    audit_sync: bool = True

    llm_provider: str = "none"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 8.0
    llm_max_retries: int = 2

    api_ingest_key: str = "dev-ingest-key"
    api_reviewer_key: str = "dev-reviewer-key"
    api_admin_key: str = "dev-admin-key"

    request_limit_per_minute: int = 120


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
