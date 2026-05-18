from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-4-5"
    database_url: str = "postgresql+asyncpg://choir:choir@localhost:5432/choir"
    redis_url: str = "redis://localhost:6379"
    webhook_base_url: str = ""
    log_level: str = "INFO"
    nudge_silence_seconds: int = Field(default=300, ge=10)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
