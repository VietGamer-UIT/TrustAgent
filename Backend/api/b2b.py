"""B2B endpoint: POST /api/v1/audit — one call for an enterprise agent to check an action."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from api.deps import get_pipeline, get_repo, one_step
from api.schemas import AuditRequest, AuditResult
from forensics.database.repository import AuditRepository
from forensics.pipeline import AuditPipeline

router = APIRouter(prefix="/api/v1", tags=["B2B"])


@router.post(
    "/audit",
    response_model=AuditResult,
    summary="Kiểm tra một bước trên dữ kiện máy đọc (chưa xác nhận, không bao giờ trả compliant)",
)
async def audit_transaction(
    body: AuditRequest,
    request: Request,
    pipeline: Annotated[AuditPipeline, Depends(get_pipeline)],
    repo: Annotated[AuditRepository, Depends(get_repo)],
) -> AuditResult:
    return await one_step(request, body.description, pipeline, repo)
