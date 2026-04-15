from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = Field(default="graph-rag-qa")
    app_version: str = Field(default="0.1.0")
    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=8000)
    log_level: str = Field(default="INFO")

    openai_api_base: str = Field(default="https://api.openai.com/v1")
    openai_api_key: str = Field(default="")
    reasoning_model: str = Field(default="gpt-4o-mini")

    wikidata_endpoint: str = Field(default="https://query.wikidata.org/sparql")
    wikidata_language: str = Field(default="en")
    wikidata_timeout_seconds: int = Field(default=20)
    wikidata_retry_count: int = Field(default=3)
    wikidata_retry_backoff_seconds: float = Field(default=1.5)
    wikidata_user_agent: str = Field(default="graph-rag-qa/0.1.0 (https://github.com/example/graph-rag-qa)")
    openai_api_base: str | None = Field(default=None, validation_alias="OPENAI_API_BASE")
    openai_api_key: str | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", validation_alias="OPENAI_MODEL")
    openai_timeout_seconds: float = Field(default=30.0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
