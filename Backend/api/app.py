"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api import b2b, forensics
from forensics.config import Settings, get_settings
from forensics.database.session import Database
from forensics.pipeline import AuditPipeline

VERSION = "2.0.0"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    db = Database(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        await db.create_tables()
        yield
        await db.dispose()

    app = FastAPI(title="TrustAgent API", version=VERSION, lifespan=lifespan)
    app.state.settings = settings
    app.state.db = db
    app.state.pipeline = AuditPipeline(settings)

    @app.get("/health", tags=["ops"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": VERSION}

    app.include_router(b2b.router)
    app.include_router(forensics.router)
    if settings.enable_legacy_document_flow:
        from legacy.routes import router as legacy_router

        app.include_router(legacy_router)
    return app
