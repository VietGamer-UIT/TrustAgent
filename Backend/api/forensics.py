"""Forensics endpoints: verify a description and read the audit log."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from api.deps import get_pipeline, get_repo, one_step
from api.schemas import AnyStatus, AuditListResponse, AuditRecord, AuditResult, VerifyRequest
from forensics.database.repository import AuditRepository
from forensics.pipeline import AuditPipeline

router = APIRouter(prefix="/api/v1/forensics", tags=["forensics"])


@router.post("/verify", response_model=AuditResult, summary="Kiểm chứng và lưu audit log")
async def verify(
    body: VerifyRequest,
    request: Request,
    pipeline: Annotated[AuditPipeline, Depends(get_pipeline)],
    repo: Annotated[AuditRepository, Depends(get_repo)],
) -> AuditResult:
    return await one_step(request, body.user_input, pipeline, repo)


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
) -> AuditListResponse:
    records, total = await repo.list_recent(
        limit=limit, offset=offset, scenario_type=scenario_type, status=status_filter
    )
    return AuditListResponse(
        items=[AuditRecord.model_validate(r) for r in records], total=total, limit=limit, offset=offset
    )
