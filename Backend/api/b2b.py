"""B2B endpoint: POST /api/v1/audit — one call for an enterprise agent to check an action."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from api.deps import get_pipeline, get_repo, run_and_record
from api.schemas import AuditRequest, AuditResult, ViolationItem
from forensics.database.repository import AuditRepository
from forensics.pipeline import AuditPipeline

router = APIRouter(prefix="/api/v1", tags=["B2B"])


def _verify_api_key(request: Request, x_api_key: Annotated[str | None, Header()] = None) -> str:
    expected_key = request.app.state.settings.trustagent_api_key.strip()
    if not expected_key:
        return "dev"
    if not x_api_key or not hmac.compare_digest(x_api_key.strip().encode(), expected_key.encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key.")
    return x_api_key


@router.post("/audit", response_model=AuditResult, summary="Kiểm toán pháp lý một hành vi/giao dịch")
async def audit_transaction(
    request: AuditRequest,
    _: Annotated[str, Depends(_verify_api_key)],
    pipeline: Annotated[AuditPipeline, Depends(get_pipeline)],
    repo: Annotated[AuditRepository, Depends(get_repo)],
) -> AuditResult:
    audit_id, outcome = await run_and_record(request.description, pipeline, repo)
    return AuditResult(
        audit_id=audit_id,
        is_compliant=outcome.is_compliant,
        z3_status=outcome.z3_status,
        scenario=outcome.scenario,
        violations=[
            ViolationItem(
                rule=v["rule_name"],
                detail=v["violation_detail"],
                severity=v["severity"],
                legal_ref=v["legal_reference"],
            )
            for v in outcome.violations
        ],
        explanation=outcome.explanation,
        extraction_mode=outcome.extraction_mode,
        duration_ms=outcome.duration_ms,
    )
