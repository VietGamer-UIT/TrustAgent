"""FastAPI application factory."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api import b2b, facts, forensics, rules
from api.security import SecurityMiddleware, parse_api_keys
from forensics.config import Settings, get_settings
from forensics.database.session import Database
from forensics.pipeline import AuditPipeline

VERSION = "2.0.0"
UPLOAD_PATH = "/api/v1/kiem-tra/upload"
DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})


def _check_security_settings(settings: Settings) -> dict[str, str]:
    """Refuse to start with an unsafe configuration. Returns {api_key: tenant}."""
    keys = parse_api_keys(settings.trustagent_api_keys)
    if settings.is_production:
        if settings.allow_insecure_dev:
            raise RuntimeError("ALLOW_INSECURE_DEV must not be set when APP_ENV=production.")
        if not keys:
            raise RuntimeError("APP_ENV=production needs TRUSTAGENT_API_KEYS (tenant:key,...).")
    elif not keys and not settings.allow_insecure_dev:
        raise RuntimeError("Set TRUSTAGENT_API_KEYS, or ALLOW_INSECURE_DEV=true to run locally without keys.")
    if settings.serverless and settings.database_url.startswith("sqlite"):
        raise RuntimeError(
            "On Vercel, set DATABASE_URL to a Postgres database (for example Neon). "
            "A function has no disk that keeps a SQLite file between requests or instances."
        )
    return keys


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    keys = _check_security_settings(settings)
    db = Database(settings.database_url, serverless=settings.serverless)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        await db.create_tables()
        yield
        await db.dispose()

    docs = not settings.is_production
    app = FastAPI(
        title="TrustAgent API",
        version=VERSION,
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.state.settings = settings
    app.state.db = db
    app.state.pipeline = AuditPipeline(settings)

    # Vercel sets VERCEL_GIT_COMMIT_SHA; the smoke test compares it with the commit just merged.
    commit = os.environ.get("VERCEL_GIT_COMMIT_SHA", "")[:7]

    @app.get("/health", tags=["ops"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": VERSION, "commit": commit}

    app.include_router(facts.router)
    app.include_router(b2b.router)
    app.include_router(forensics.router)
    app.include_router(rules.router)
    if settings.enable_legacy_document_flow:
        from legacy.routes import router as legacy_router

        app.include_router(legacy_router)

    # Added first = runs inside CORS, so CORS preflights are answered without an API key.
    app.add_middleware(
        SecurityMiddleware,
        api_keys=keys,
        allow_insecure_dev=settings.allow_insecure_dev,
        # Docs paths skip the key check; in production they are not mounted, so they answer 404.
        public_paths=frozenset({"/health"}) | DOCS_PATHS,
        # Swagger UI (development only; 404 in production) loads its own scripts.
        csp_exempt_paths=DOCS_PATHS,
        max_body_bytes=settings.max_request_bytes,
        # Multipart framing adds a little on top of the file itself.
        body_limits={UPLOAD_PATH: settings.upload_max_bytes + 16 * 1024},
        rate_limit_per_minute=settings.rate_limit_per_minute,
        failed_key_limit_per_minute=settings.failed_key_limit_per_minute,
        trusted_proxy_hops=settings.trusted_proxy_hops,
    )
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-API-Key"],
        )
    return app
