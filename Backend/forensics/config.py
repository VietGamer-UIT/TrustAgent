"""Application settings, read from environment variables (and a root `.env` in local dev)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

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

    # Anything but these two is a typo and fails at startup instead of silently running as dev.
    app_env: Literal["development", "production"] = "development"
    database_url: str = _DEFAULT_SQLITE

    gemini_api_key: str = Field(default="", validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"))
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_s: float = 20.0
    # LLM is opt-in: without this flag the parser stays keyword-only even when a key exists.
    trustagent_llm_extraction: bool = False

    z3_timeout_ms: int = 5000

    enable_legacy_document_flow: bool = False

    # API keys per tenant: "tenant:key,tenant:key". Required in production; every route but /health needs one.
    trustagent_api_keys: str = ""
    # Development only: run without any API key (every caller is tenant "dev"). Refused in production.
    allow_insecure_dev: bool = False
    # Comma-separated browser origins allowed to call the API directly. Empty = no CORS headers at all.
    cors_origins: str = ""

    max_request_bytes: int = 64 * 1024
    upload_max_bytes: int = 1024 * 1024  # e-invoice XML files are tens of KB
    rate_limit_per_minute: int = 60
    # Requests with a missing or wrong API key allowed per client address per minute; then 429 for that address.
    failed_key_limit_per_minute: int = 10
    # Proxies in front of the API that append to X-Forwarded-For (Vercel: 1). 0 = use the socket address.
    trusted_proxy_hops: int = Field(default=0, ge=0)
    # How long a fact sheet from /api/v1/facts/extract can be confirmed.
    extraction_ttl_minutes: int = Field(default=30, ge=1, le=24 * 60)
    # Upper bound for one check (LLM + Z3). The worker thread may keep running after the client gets 504.
    request_timeout_s: float = 30.0

    # Vercel sets VERCEL=1 in its functions: no writable disk to keep data on, and instances may freeze between requests.
    serverless: bool = Field(default=False, validation_alias=AliasChoices("VERCEL"))

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_enabled(self) -> bool:
        return self.trustagent_llm_extraction and bool(self.gemini_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
