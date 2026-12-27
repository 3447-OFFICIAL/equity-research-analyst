from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    secret_key: str = Field(..., description="Secret key for JWT generation")
    database_url: str = "postgresql+psycopg://equity:equity@localhost:5432/equity_research"
    pinecone_api_key: str
    pinecone_index: str = "equity-research"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"
    openai_api_key: str
    fmp_api_key: str = Field(default="demo", description="FMP API Key")
    sec_user_agent: str = Field(default="AI Equity Research Analyst contact@example.com")
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/0"
    langchain_tracing_v2: bool = False
    langchain_api_key: str | None = None
    langchain_project: str = "equity-research-analyst"
    ws_ticket_ttl_seconds: int = 60
    admin_email: str | None = None
    admin_password: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
