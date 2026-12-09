"""Legacy routes, mounted only when ENABLE_LEGACY_DOCUMENT_FLOW=true."""

from __future__ import annotations

import asyncio
import tempfile
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field

from api.deps import run_blocking
from forensics.privacy import redact_pii
from legacy.flow import run_document_flow
from legacy.lookup import answer_legal_question

router = APIRouter(prefix="/api/v1", tags=["legacy"])

# The document agent only reads XML e-invoices.
ALLOWED_EXTENSIONS = {".xml"}
ALLOWED_MIME = {"application/xml", "text/xml"}
_CHUNK = 64 * 1024


def _run_flow(incident_id: str, path: str) -> dict:
    """The flow parses XML synchronously, so it gets its own event loop in a worker thread."""
    return asyncio.run(run_document_flow(incident_id, [path]))


def _media_type(content_type: str | None) -> str:
    """'text/xml; charset=utf-8' -> 'text/xml'."""
    return (content_type or "").split(";", 1)[0].strip().lower()


@router.post("/kiem-tra/upload")
async def upload_kiem_tra(request: Request, file: Annotated[UploadFile, File()]):
    """Check one XML e-invoice. The client's filename is never used on disk."""
    if (
        Path(file.filename or "").suffix.lower() not in ALLOWED_EXTENSIONS
        or _media_type(file.content_type) not in ALLOWED_MIME
    ):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Chỉ nhận hóa đơn điện tử dạng XML.")

    limit = request.app.state.settings.upload_max_bytes
    incident_id = str(uuid.uuid4())
    # ignore_cleanup_errors: after a timeout the abandoned worker may still hold the file open (Windows).
    with tempfile.TemporaryDirectory(prefix="trustagent-upload-", ignore_cleanup_errors=True) as tmp:
        path = Path(tmp) / f"{incident_id}.xml"
        size = 0
        with path.open("wb") as out:
            while chunk := await file.read(_CHUNK):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(
                        status.HTTP_413_CONTENT_TOO_LARGE, f"Tệp vượt giới hạn {limit:,} byte.".replace(",", ".")
                    )
                out.write(chunk)
        # TemporaryDirectory removes the file on every exit path, including errors in the flow.
        return await run_blocking(request, _run_flow, incident_id, str(path))


class LegalQueryRequest(BaseModel):
    query: str = Field(min_length=3, max_length=1000)


class LegalQueryResponse(BaseModel):
    answer: str
    context: str


@router.post("/tra-cuu-luat", response_model=LegalQueryResponse)
async def tra_cuu_luat(body: LegalQueryRequest, request: Request) -> LegalQueryResponse:
    answer, context = await run_blocking(
        request, answer_legal_question, redact_pii(body.query), request.app.state.settings
    )
    return LegalQueryResponse(answer=answer, context=context)
