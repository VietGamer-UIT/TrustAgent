"""Audit log and pending fact sheets. Every query is scoped to one tenant.

The audit log is insert and select only. A fact sheet is inserted, then marked used once.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import Select, delete, desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from forensics.database.models import AuditLog, FactExtraction

if TYPE_CHECKING:
    from forensics.pipeline import AuditOutcome


class AuditRepository:
    def __init__(self, db: AsyncSession, tenant_id: str) -> None:
        self._db = db
        self._tenant = tenant_id

    async def save(
        self,
        *,
        user_input: str,
        outcome: AuditOutcome,
        basis: str,
        machine_facts: list[dict[str, Any]],
        confirmed_facts: dict[str, dict[str, Any]] | None = None,
        changed_facts: list[dict[str, Any]] | None = None,
    ) -> AuditLog:
        fields = asdict(outcome)
        fields.pop("checks", None)  # per-rule outcomes go back to the caller; the record keeps violations
        audit = AuditLog(
            id=str(uuid.uuid4()),
            tenant_id=self._tenant,
            user_input=user_input,
            scenario_type=fields.pop("scenario"),
            basis=basis,
            machine_facts=machine_facts,
            confirmed_facts=confirmed_facts,
            changed_facts=changed_facts or [],
            **fields,
        )
        self._db.add(audit)
        await self._db.flush()
        return audit

    async def get_by_id(self, audit_id: str) -> AuditLog | None:
        stmt = select(AuditLog).where(AuditLog.id == audit_id, AuditLog.tenant_id == self._tenant)
        return (await self._db.execute(stmt)).scalar_one_or_none()

    def _filtered(
        self, stmt: Select, scenario_type: str | None, status: str | None, ids: list[str] | None = None
    ) -> Select:
        stmt = stmt.where(AuditLog.tenant_id == self._tenant)
        if ids is not None:
            stmt = stmt.where(AuditLog.id.in_(ids))
        if scenario_type is not None:
            stmt = stmt.where(AuditLog.scenario_type == scenario_type)
        if status is not None:
            stmt = stmt.where(AuditLog.status == status)
        return stmt

    async def list_recent(
        self,
        *,
        limit: int,
        offset: int,
        scenario_type: str | None = None,
        status: str | None = None,
        ids: list[str] | None = None,
    ) -> tuple[list[AuditLog], int]:
        """One page of the tenant's records (newest first) and the total matching the same filters."""
        page = self._filtered(select(AuditLog), scenario_type, status, ids)
        page = page.order_by(desc(AuditLog.created_at)).limit(limit).offset(offset)
        count = self._filtered(select(func.count()).select_from(AuditLog), scenario_type, status, ids)
        items = list((await self._db.execute(page)).scalars().all())
        return items, (await self._db.execute(count)).scalar_one()


class Claim(StrEnum):
    OK = "ok"
    USED = "used"  # this tenant's sheet, already confirmed once
    MISSING = "missing"  # unknown, expired, or another tenant's: indistinguishable to the caller


def _now() -> datetime:
    return datetime.now(UTC)


class ExtractionRepository:
    def __init__(self, db: AsyncSession, tenant_id: str) -> None:
        self._db = db
        self._tenant = tenant_id

    async def save(
        self, *, text: str, extraction_mode: str, readings: list[dict[str, Any]], ttl: timedelta
    ) -> FactExtraction:
        now = _now()
        # Expired sheets of every tenant are of no use to anyone; clear them as new ones arrive.
        await self._db.execute(delete(FactExtraction).where(FactExtraction.expires_at < now))
        row = FactExtraction(
            id=str(uuid.uuid4()),
            tenant_id=self._tenant,
            created_at=now,
            expires_at=now + ttl,
            redacted_text=text,
            extraction_mode=extraction_mode,
            readings=readings,
        )
        self._db.add(row)
        await self._db.flush()
        return row

    async def open(self, extraction_id: str) -> tuple[Claim, FactExtraction | None]:
        """The tenant's unexpired, unused sheet, or why there is none."""
        stmt = select(FactExtraction).where(
            FactExtraction.id == extraction_id, FactExtraction.tenant_id == self._tenant
        )
        row = (await self._db.execute(stmt)).scalar_one_or_none()
        if row is None or _aware(row.expires_at) <= _now():
            return Claim.MISSING, None
        if row.used_at is not None:
            return Claim.USED, None
        return Claim.OK, row

    async def mark_used(self, extraction_id: str) -> bool:
        """Mark the sheet used; False if another request got there first or it expired meanwhile."""
        now = _now()
        stmt = (
            update(FactExtraction)
            .where(
                FactExtraction.id == extraction_id,
                FactExtraction.tenant_id == self._tenant,
                FactExtraction.used_at.is_(None),
                FactExtraction.expires_at > now,
            )
            .values(used_at=now)
            # The row is decided in SQL; do not re-evaluate the clause on loaded objects (SQLite gives naive times).
            .execution_options(synchronize_session=False)
        )
        return (await self._db.execute(stmt)).rowcount == 1


def _aware(moment: datetime) -> datetime:
    # SQLite hands back naive datetimes; they were written in UTC.
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
