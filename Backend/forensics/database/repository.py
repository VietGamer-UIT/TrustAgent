"""Audit log access. Insert and select only; every query is scoped to one tenant."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from typing import TYPE_CHECKING

from sqlalchemy import Select, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from forensics.database.models import AuditLog

if TYPE_CHECKING:
    from forensics.pipeline import AuditOutcome


class AuditRepository:
    def __init__(self, db: AsyncSession, tenant_id: str) -> None:
        self._db = db
        self._tenant = tenant_id

    async def save(self, *, user_input: str, outcome: AuditOutcome) -> AuditLog:
        fields = asdict(outcome)
        audit = AuditLog(
            id=str(uuid.uuid4()),
            tenant_id=self._tenant,
            user_input=user_input,
            scenario_type=fields.pop("scenario"),
            **fields,
        )
        self._db.add(audit)
        await self._db.flush()
        return audit

    async def get_by_id(self, audit_id: str) -> AuditLog | None:
        stmt = select(AuditLog).where(AuditLog.id == audit_id, AuditLog.tenant_id == self._tenant)
        return (await self._db.execute(stmt)).scalar_one_or_none()

    def _filtered(self, stmt: Select, scenario_type: str | None, status: str | None) -> Select:
        stmt = stmt.where(AuditLog.tenant_id == self._tenant)
        if scenario_type is not None:
            stmt = stmt.where(AuditLog.scenario_type == scenario_type)
        if status is not None:
            stmt = stmt.where(AuditLog.status == status)
        return stmt

    async def list_recent(
        self, *, limit: int, offset: int, scenario_type: str | None = None, status: str | None = None
    ) -> tuple[list[AuditLog], int]:
        """One page of the tenant's records (newest first) and the total matching the same filters."""
        page = self._filtered(select(AuditLog), scenario_type, status)
        page = page.order_by(desc(AuditLog.created_at)).limit(limit).offset(offset)
        count = self._filtered(select(func.count()).select_from(AuditLog), scenario_type, status)
        items = list((await self._db.execute(page)).scalars().all())
        return items, (await self._db.execute(count)).scalar_one()
