"""Audit log table. Rows are insert-only: the repository has no update or delete.

JSON (not JSONB) keeps one schema for SQLite in development and PostgreSQL in Docker.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class AuditLog(Base):
    """One check: the redacted input and what the rule engine decided."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    # Owner of the record. Every read is filtered by it, so a tenant only ever sees its own checks.
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)
    # Input after redact_pii (CCCD, phone, email, bank account removed).
    user_input: Mapped[str] = mapped_column(Text, nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # compliant | violation | needs_review | out_of_scope
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    violations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    missing_facts: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_mode: Mapped[str] = mapped_column(String(10), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)

    def __repr__(self) -> str:
        return f"<AuditLog id={self.id[:8]} status={self.status}>"
