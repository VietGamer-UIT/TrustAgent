"""Legacy routes, mounted only when ENABLE_LEGACY_DOCUMENT_FLOW=true."""

from __future__ import annotations

import os
import shutil
import uuid
from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile
from pydantic import BaseModel

from forensics.config import BACKEND_DIR
from legacy.flow import run_document_flow
from legacy.lookup import answer_legal_question

router = APIRouter(prefix="/api/v1", tags=["legacy"])

UPLOAD_DIR = BACKEND_DIR / "uploads"


@router.post("/kiem-tra/upload")
async def upload_kiem_tra(request: Request, file: Annotated[UploadFile, File()]):
    incident_id = request.query_params.get("ma_phien", str(uuid.uuid4()))
    UPLOAD_DIR.mkdir(exist_ok=True)
    file_path = os.path.join(UPLOAD_DIR, f"{incident_id}_{file.filename}")
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    resp = await run_document_flow(incident_id, [file_path])
    if os.path.exists(file_path):
        os.remove(file_path)
    resp["ten_file_goc"] = file.filename
    return resp


class LegalQueryRequest(BaseModel):
    query: str


class LegalQueryResponse(BaseModel):
    answer: str
    context: str


@router.post("/tra-cuu-luat", response_model=LegalQueryResponse)
async def tra_cuu_luat(body: LegalQueryRequest, request: Request) -> LegalQueryResponse:
    answer, context = answer_legal_question(body.query, request.app.state.settings)
    return LegalQueryResponse(answer=answer, context=context)
