"""Application settings, read from environment variables (and a root `.env` in local dev)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

FORENSICS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = FORENSICS_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent
LEGAL_DATA_DIR = FORENSICS_DIR / "rag" / "legal_data"
_DEFAULT_SQLITE = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'trustagent_forensics.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
        env_ignore_empty=True,
    )

    app_env: str = "development"
    database_url: str = _DEFAULT_SQLITE

    gemini_api_key: str = Field(default="", validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"))
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_s: float = 20.0
    # LLM is opt-in: without this flag the parser stays keyword-only even when a key exists.
    trustagent_llm_extraction: bool = False

    z3_timeout_ms: int = 5000

    enable_legacy_document_flow: bool = False

    # Key required on POST /api/v1/audit. Empty = no check (dev only; tightened in the security pass).
    trustagent_api_key: str = ""

    @property
    def llm_enabled(self) -> bool:
        return self.trustagent_llm_extraction and bool(self.gemini_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
