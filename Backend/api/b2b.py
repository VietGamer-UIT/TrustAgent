"""B2B endpoint: POST /api/v1/audit — one call for an enterprise agent to check an action."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from api.deps import get_pipeline, get_repo, run_and_record, to_result
from api.schemas import AuditRequest, AuditResult
from forensics.database.repository import AuditRepository
from forensics.pipeline import AuditPipeline

router = APIRouter(prefix="/api/v1", tags=["B2B"])


@router.post("/audit", response_model=AuditResult, summary="Kiểm toán pháp lý một hành vi/giao dịch")
async def audit_transaction(
    body: AuditRequest,
    request: Request,
    pipeline: Annotated[AuditPipeline, Depends(get_pipeline)],
    repo: Annotated[AuditRepository, Depends(get_repo)],
) -> AuditResult:
    audit_id, outcome = await run_and_record(request, body.description, pipeline, repo)
    return to_result(audit_id, outcome)
