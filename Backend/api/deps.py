"""FastAPI dependencies. Per-app objects live on `app.state` (set in api.app.create_app)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Callable
from dataclasses import asdict
from typing import Annotated, TypeVar

import anyio.to_thread
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas import AuditResult, ScenarioFacts
from forensics.database.repository import AuditRepository, ExtractionRepository
from forensics.factsheet import as_record, summary
from forensics.pipeline import AuditPipeline
from forensics.privacy import redact_pii

T = TypeVar("T")


def get_tenant(request: Request) -> str:
    # Set by SecurityMiddleware after the API key was checked.
    return request.state.tenant


def get_pipeline(request: Request) -> AuditPipeline:
    return request.app.state.pipeline


async def get_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    # One session (one transaction) per request, shared by every repository below.
    async for session in request.app.state.db.session():
        yield session


def get_repo(request: Request, session: Annotated[AsyncSession, Depends(get_session)]) -> AuditRepository:
    return AuditRepository(session, get_tenant(request))


def get_extractions(request: Request, session: Annotated[AsyncSession, Depends(get_session)]) -> ExtractionRepository:
    return ExtractionRepository(session, get_tenant(request))


async def run_blocking(request: Request, fn: Callable[..., T], *args: object) -> T:
    """Run blocking work (Z3, LLM calls) in a worker thread under the request deadline."""
    timeout = request.app.state.settings.request_timeout_s
    try:
        # abandon_on_cancel: on timeout the client gets 504 now; the thread finishes in the background.
        return await asyncio.wait_for(anyio.to_thread.run_sync(fn, *args, abandon_on_cancel=True), timeout=timeout)
    except TimeoutError:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="Kiểm tra mất quá nhiều thời gian. Vui lòng thử lại."
        ) from None


async def one_step(request: Request, text: str, pipeline: AuditPipeline, repo: AuditRepository) -> AuditResult:
    """Redact, read the facts and judge them in one call, store the redacted input. Nobody confirmed the facts,
    so the answer is never compliant (see forensics.pipeline)."""
    clean = redact_pii(text)
    extraction, outcome = await run_blocking(request, pipeline.one_step, clean)
    stored = as_record(extraction.readings)
    record = await repo.save(user_input=clean, outcome=outcome, basis="machine_read", machine_facts=summary(stored))
    return AuditResult(
        audit_id=record.id,
        is_compliant=False,
        facts_confirmed=False,
        scenarios=[ScenarioFacts.model_validate(r) for r in stored],
        **asdict(outcome),
    )
