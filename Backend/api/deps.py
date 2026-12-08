"""FastAPI dependencies. Per-app objects live on `app.state` (set in main.create_app)."""

from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Request

from forensics.database.repository import AuditRepository
from forensics.pipeline import AuditOutcome, AuditPipeline


def get_pipeline(request: Request) -> AuditPipeline:
    return request.app.state.pipeline


async def get_repo(request: Request) -> AsyncGenerator[AuditRepository, None]:
    async for session in request.app.state.db.session():
        yield AuditRepository(session)


async def run_and_record(text: str, pipeline: AuditPipeline, repo: AuditRepository) -> tuple[str, AuditOutcome]:
    outcome = pipeline.run(text)
    record = await repo.save(
        user_input=text,
        scenario_type=outcome.scenario,
        legal_thresholds=outcome.legal_thresholds,
        z3_status=outcome.z3_status,
        is_compliant=outcome.is_compliant,
        violations=outcome.violations,
        explanation=outcome.explanation,
        duration_ms=outcome.duration_ms,
    )
    return record.id, outcome
