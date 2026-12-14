from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Secrets
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")

    # Model & ASR Defaults
    pacific_model_provider: str = Field(default="google_genai", alias="PACIFIC_MODEL_PROVIDER")
    pacific_llm_model: str = Field(default="gemini-4-hydrogen", alias="PACIFIC_LLM_MODEL")
    pacific_vlm_model: str = Field(default="gemini-4-hydrogen", alias="PACIFIC_VLM_MODEL")
    pacific_asr_provider: str = Field(default="google_genai", alias="PACIFIC_ASR_PROVIDER")
    pacific_asr_model: str = Field(default="gemini-transcribe-1", alias="PACIFIC_ASR_MODEL")
    pacific_embedding_model: str = Field(
        default="gemini-embedding-2", alias="PACIFIC_EMBEDDING_MODEL"
    )
    pacific_embedding_dim: int = Field(default=768, alias="PACIFIC_EMBEDDING_DIM")

    # Database & Storage
    pacific_database_url: str = Field(
        default="postgresql+asyncpg://pacific:pacific@127.0.0.1:5432/pacific",
        alias="PACIFIC_DATABASE_URL",
    )
    pacific_storage_dir: Path = Field(
        default=ROOT_DIR / ".pacific_data",
        alias="PACIFIC_STORAGE_DIR",
    )
    pacific_skills_dir: Path = Field(
        default=ROOT_DIR / "skills",
        alias="PACIFIC_SKILLS_DIR",
    )
    pacific_host: str = Field(default="127.0.0.1", alias="PACIFIC_HOST")
    pacific_port: int = Field(default=8000, alias="PACIFIC_PORT")

    @property
    def is_postgres(self) -> bool:
        return self.pacific_database_url.startswith("postgresql")

    @property
    def sync_database_url(self) -> str:
        return self.pacific_database_url.replace("+asyncpg", "+psycopg").replace("+aiosqlite", "")


def get_settings() -> Settings:
    return Settings()
