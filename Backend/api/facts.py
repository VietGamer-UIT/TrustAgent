"""Two-step check: read the facts with their evidence, then judge the facts a person confirmed."""

from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from api.deps import get_extractions, get_pipeline, get_repo, run_blocking
from api.schemas import ExtractRequest, ExtractResponse, ScenarioFacts, VerifiedResult, VerifyFactsRequest
from forensics.database.repository import AuditRepository, Claim, ExtractionRepository
from forensics.facts import ScenarioType
from forensics.factsheet import ConfirmationError, as_record, changes, confirm, summary
from forensics.pipeline import AuditPipeline
from forensics.privacy import redact_pii

router = APIRouter(prefix="/api/v1/facts", tags=["facts"])

_GONE = "Không tìm thấy bản trích xuất, hoặc bản này đã hết hạn. Hãy đọc lại mô tả."
_USED = "Bản trích xuất này đã được xác nhận. Hãy đọc lại mô tả để kiểm tra lần nữa."


@router.post("/extract", response_model=ExtractResponse, summary="Đọc dữ kiện từ mô tả, kèm bằng chứng")
async def extract(
    body: ExtractRequest,
    request: Request,
    pipeline: Annotated[AuditPipeline, Depends(get_pipeline)],
    extractions: Annotated[ExtractionRepository, Depends(get_extractions)],
) -> ExtractResponse:
    clean = redact_pii(body.description)
    named = [ScenarioType(s) for s in body.scenarios]
    extraction = await run_blocking(request, pipeline.extract, clean, named)
    stored = as_record(extraction.readings)
    ttl = timedelta(minutes=request.app.state.settings.extraction_ttl_minutes)
    row = await extractions.save(text=clean, extraction_mode=extraction.extraction_mode, readings=stored, ttl=ttl)
    return ExtractResponse(
        extraction_id=row.id,
        expires_at=row.expires_at,
        redacted_text=clean,
        extraction_mode=extraction.extraction_mode,
        scenarios=[ScenarioFacts.model_validate(r) for r in stored],
    )


@router.post(
    "/verify",
    response_model=VerifiedResult,
    summary="Kết luận trên dữ kiện đã xác nhận và lưu audit log",
    responses={
        404: {"description": "Bản trích xuất không tồn tại, đã hết hạn hoặc thuộc tenant khác"},
        409: {"description": "Bản trích xuất đã được xác nhận một lần"},
        422: {"description": "Thiếu dữ kiện có used_by_rules, sai lĩnh vực hoặc sai kiểu; detail là chuỗi tiếng Việt"},
    },
)
async def verify(
    body: VerifyFactsRequest,
    request: Request,
    pipeline: Annotated[AuditPipeline, Depends(get_pipeline)],
    extractions: Annotated[ExtractionRepository, Depends(get_extractions)],
    repo: Annotated[AuditRepository, Depends(get_repo)],
) -> VerifiedResult:
    extraction_id = str(body.extraction_id)
    claim, row = await extractions.open(extraction_id)
    if claim == Claim.USED:
        raise HTTPException(status.HTTP_409_CONFLICT, _USED)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _GONE)
    try:
        confirmed = confirm(row.readings, body.facts)
    except ConfirmationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if not await extractions.mark_used(extraction_id):
        raise HTTPException(status.HTTP_409_CONFLICT, _USED)
    outcome = await run_blocking(request, pipeline.decide, confirmed, row.extraction_mode)
    changed = changes(row.readings, body.facts)
    record = await repo.save(
        user_input=row.redacted_text,
        outcome=outcome,
        basis="confirmed",
        machine_facts=summary(row.readings),
        confirmed_facts={scenario.value: facts.model_dump() for scenario, facts in confirmed.items()},
        changed_facts=changed,
    )
    return VerifiedResult(
        audit_id=record.id, is_compliant=outcome.is_compliant, changed_facts=changed, **asdict(outcome)
    )
