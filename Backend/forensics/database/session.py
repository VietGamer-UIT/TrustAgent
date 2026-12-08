"""Async database engine owned by one app instance (SQLite locally, PostgreSQL via DATABASE_URL)."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from forensics.database.models import AuditLog, Base


def normalize_db_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+asyncpg://", 1)
    if url.startswith("sqlite:///"):
        return url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    return url


class Database:
    def __init__(self, url: str) -> None:
        self.engine = create_async_engine(normalize_db_url(url))
        self._sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def create_tables(self) -> None:
        async with self.engine.begin() as conn:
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
