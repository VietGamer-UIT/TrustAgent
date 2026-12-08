"""FastAPI dependencies. Per-app objects live on `app.state` (set in api.app.create_app)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Callable
from typing import TypeVar

import anyio.to_thread
from fastapi import HTTPException, Request, status

from forensics.database.repository import AuditRepository
from forensics.pipeline import AuditOutcome, AuditPipeline
from forensics.privacy import redact_pii

T = TypeVar("T")


def get_tenant(request: Request) -> str:
    # Set by SecurityMiddleware after the API key was checked.
    return request.state.tenant


def get_pipeline(request: Request) -> AuditPipeline:
    return request.app.state.pipeline


async def get_repo(request: Request) -> AsyncGenerator[AuditRepository, None]:
    async for session in request.app.state.db.session():
        yield AuditRepository(session, get_tenant(request))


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


async def run_and_record(
    request: Request, text: str, pipeline: AuditPipeline, repo: AuditRepository
) -> tuple[str, AuditOutcome]:
    """Redact, run the pipeline under the deadline, store the redacted input."""
    clean = redact_pii(text)
    outcome = await run_blocking(request, pipeline.run, clean)
    record = await repo.save(
        user_input=clean,
        scenario_type=outcome.scenario,
        legal_thresholds=outcome.legal_thresholds,
        z3_status=outcome.z3_status,
        is_compliant=outcome.is_compliant,
        violations=outcome.violations,
        explanation=outcome.explanation,
        duration_ms=outcome.duration_ms,
    )
    return record.id, outcome
