from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ContractGuard AI"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://contractguard:contractguard_dev_only@127.0.0.1:5433/contractguard"
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    auth_secret: str = ""
    auth_token_ttl_minutes: int = 30
    api_client_token_ttl_minutes: int = 15
    enable_dev_bootstrap: bool = False
    dev_admin_email: str = ""
    dev_admin_password: str = ""
    dev_bootstrap_token: str = ""
    storage_root: Path = Path(__file__).resolve().parents[2] / "storage"
    max_upload_bytes: int = 26_214_400
    retrieval_top_k: int = 5
    embedding_provider: str = "development"
    openai_api_key: str = ""
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimensions: int = 384
    evaluation_provider: str = "development"
    openai_evaluation_model: str = "gpt-5-mini"
    prompt_version: str = "contract-review-v2"

    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore", case_sensitive=False)

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
