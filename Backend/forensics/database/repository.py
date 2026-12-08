"""Audit log access. Insert and select only; every query is scoped to one tenant."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from forensics.database.models import AuditLog


class AuditRepository:
    def __init__(self, db: AsyncSession, tenant_id: str) -> None:
        self._db = db
        self._tenant = tenant_id

    async def save(
        self,
        *,
        user_input: str,
        scenario_type: str | None,
        legal_thresholds: dict[str, Any] | None,
        z3_status: str | None,
        is_compliant: bool | None,
        violations: list[dict] | None,
        explanation: str | None,
        duration_ms: float | None,
    ) -> AuditLog:
        audit = AuditLog(
            id=str(uuid.uuid4()),
            tenant_id=self._tenant,
            user_input=user_input,
            scenario_type=scenario_type,
            legal_thresholds=legal_thresholds,
            z3_status=z3_status,
            is_compliant=is_compliant,
            violations=violations or [],
            explanation=explanation,
            duration_ms=duration_ms,
        )
        self._db.add(audit)
        await self._db.flush()
        return audit

    async def get_by_id(self, audit_id: str) -> AuditLog | None:
        stmt = select(AuditLog).where(AuditLog.id == audit_id, AuditLog.tenant_id == self._tenant)
        return (await self._db.execute(stmt)).scalar_one_or_none()

    def _filtered(self, stmt: Select, scenario_type: str | None, is_compliant: bool | None) -> Select:
        stmt = stmt.where(AuditLog.tenant_id == self._tenant)
        if scenario_type is not None:
            stmt = stmt.where(AuditLog.scenario_type == scenario_type)
        if is_compliant is not None:
            stmt = stmt.where(AuditLog.is_compliant == is_compliant)
        return stmt

    async def list_recent(
        self, *, limit: int, offset: int, scenario_type: str | None = None, is_compliant: bool | None = None
    ) -> tuple[list[AuditLog], int]:
        """One page of the tenant's records (newest first) and the total matching the same filters."""
        page = self._filtered(select(AuditLog), scenario_type, is_compliant)
        page = page.order_by(desc(AuditLog.created_at)).limit(limit).offset(offset)
        count = self._filtered(select(func.count()).select_from(AuditLog), scenario_type, is_compliant)
        items = list((await self._db.execute(page)).scalars().all())
        return items, (await self._db.execute(count)).scalar_one()
