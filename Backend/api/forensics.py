"""Audit log endpoints: read the saved checks."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from api.deps import get_repo
from api.schemas import AnyStatus, AuditListResponse, AuditRecord
from forensics.database.repository import AuditRepository

MAX_IDS = 100


def _parse_ids(raw: str) -> list[str]:
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if len(parts) > MAX_IDS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Tối đa {MAX_IDS} mã mỗi lần.")
    try:
        return list(dict.fromkeys(str(uuid.UUID(p)) for p in parts))
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Mã bản ghi không hợp lệ.") from None


router = APIRouter(prefix="/api/v1/forensics", tags=["forensics"])


@router.get("/audit/{audit_id}", response_model=AuditRecord, summary="Xem một bản ghi audit")
async def get_audit(audit_id: uuid.UUID, repo: Annotated[AuditRepository, Depends(get_repo)]) -> AuditRecord:
    record = await repo.get_by_id(str(audit_id))
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bản ghi audit.")
    return AuditRecord.model_validate(record)


@router.get("/audit", response_model=AuditListResponse, summary="Danh sách audit log")
async def list_audits(
    repo: Annotated[AuditRepository, Depends(get_repo)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    scenario_type: str | None = Query(default=None),
    status_filter: Annotated[AnyStatus | None, Query(alias="status")] = None,
    ids: str | None = Query(
        default=None,
        max_length=MAX_IDS * 37,
        description="Chỉ lấy các bản ghi có mã trong danh sách (UUID, cách nhau bằng dấu phẩy, tối đa 100)",
    ),
) -> AuditListResponse:
    wanted = _parse_ids(ids) if ids is not None else None
    records, total = await repo.list_recent(
        limit=limit, offset=offset, scenario_type=scenario_type, status=status_filter, ids=wanted
    )
    return AuditListResponse(
        items=[AuditRecord.model_validate(r) for r in records], total=total, limit=limit, offset=offset
    )
