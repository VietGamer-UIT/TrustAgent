"""Async database engine owned by one app instance (SQLite locally, PostgreSQL via DATABASE_URL)."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from forensics.database.models import AuditLog, Base

ASYNCPG = "postgresql+asyncpg://"
# Hosted Postgres URLs (Neon, Supabase) are written for libpq. asyncpg calls sslmode "ssl" and has no channel_binding.
_LIBPQ_RENAMED = {"sslmode": "ssl"}
_LIBPQ_ONLY = {"channel_binding"}
# Any fixed number; it keeps two instances that start together from both creating the tables.
_CREATE_TABLES_LOCK = 7401


def normalize_db_url(url: str) -> str:
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            url = ASYNCPG + url[len(prefix) :]
    if url.startswith("sqlite:///"):
        return url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    if not url.startswith(ASYNCPG):
        return url
    parts = urlsplit(url)
    query = [
        (_LIBPQ_RENAMED.get(k, k), v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in _LIBPQ_ONLY
    ]
    return urlunsplit(parts._replace(query=urlencode(query)))


def engine_options(url: str, *, serverless: bool) -> dict[str, Any]:
    options: dict[str, Any] = {}
    if url.startswith(ASYNCPG):
        # A pooler in transaction mode (Neon's "-pooler" host, PgBouncer) hands each statement to any server
        # connection, so asyncpg must not reuse named prepared statements.
        options["connect_args"] = {
            "statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
        }
    if serverless:
        # A serverless instance can be frozen between requests; pooled connections would go stale while it sleeps.
        options["poolclass"] = NullPool
    return options


class Database:
    def __init__(self, url: str, *, serverless: bool = False) -> None:
        url = normalize_db_url(url)
        self.engine = create_async_engine(url, **engine_options(url, serverless=serverless))
        self._sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def create_tables(self) -> None:
        async with self.engine.begin() as conn:
            if conn.dialect.name == "postgresql":
                await conn.execute(text(f"SELECT pg_advisory_xact_lock({_CREATE_TABLES_LOCK})"))
            await conn.run_sync(Base.metadata.create_all)
            columns = await conn.run_sync(lambda c: {col["name"] for col in inspect(c).get_columns("audit_logs")})
        missing = set(AuditLog.__table__.columns.keys()) - columns
        if missing:
            # An audit_logs table from an older version (no tenant owner, unredacted input, old result shape).
            raise RuntimeError(
                f"audit_logs lacks columns {sorted(missing)} (created by an older version). "
                "Delete the old database (or `docker compose down -v`) and start again."
            )

    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        async with self._sessions() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def dispose(self) -> None:
        await self.engine.dispose()
