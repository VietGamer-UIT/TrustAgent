"""Forensics endpoints: verify a description and read the audit log."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from api.deps import get_pipeline, get_repo, run_and_record
from api.schemas import AuditListResponse, AuditRecord, VerifyRequest, VerifyResponse, ViolationDetail
from forensics.database.repository import AuditRepository
from forensics.pipeline import AuditPipeline

router = APIRouter(prefix="/api/v1/forensics", tags=["forensics"])


@router.post("/verify", response_model=VerifyResponse, summary="Kiểm chứng và lưu audit log")
async def verify(
    body: VerifyRequest,
    request: Request,
    pipeline: Annotated[AuditPipeline, Depends(get_pipeline)],
    repo: Annotated[AuditRepository, Depends(get_repo)],
) -> VerifyResponse:
    audit_id, outcome = await run_and_record(request, body.user_input, pipeline, repo)
    return VerifyResponse(
        audit_id=audit_id,
        scenario_type=outcome.scenario,
        z3_status=outcome.z3_status,
        is_compliant=outcome.is_compliant,
        violations=[ViolationDetail(**v) for v in outcome.violations],
        legal_thresholds=outcome.legal_thresholds,
        explanation=outcome.explanation,
        extraction_mode=outcome.extraction_mode,
        duration_ms=outcome.duration_ms,
    )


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
    is_compliant: bool | None = Query(default=None),
) -> AuditListResponse:
    records, total = await repo.list_recent(
        limit=limit, offset=offset, scenario_type=scenario_type, is_compliant=is_compliant
    )
    return AuditListResponse(
        items=[AuditRecord.model_validate(r) for r in records], total=total, limit=limit, offset=offset
    )
