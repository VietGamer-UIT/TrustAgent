"""The serverless setup against a real Postgres: a libpq-style URL, no pool, two instances starting together.

Runs when TEST_DATABASE_URL points at an empty Postgres database (CI starts one); skipped otherwise.
"""

from __future__ import annotations

import asyncio
import os

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from forensics.database.models import Base
from forensics.database.session import Database
from tests.conftest import ACME, make_settings

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def empty_database():
    async def drop() -> None:
        db = Database(URL)
        async with db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await db.dispose()

    asyncio.run(drop())
    yield
    asyncio.run(drop())


def test_instances_starting_together_create_the_tables_once(empty_database):
    async def start_many() -> None:
        dbs = [Database(URL, serverless=True) for _ in range(5)]
        await asyncio.gather(*(db.create_tables() for db in dbs))
        await asyncio.gather(*(db.dispose() for db in dbs))

    asyncio.run(start_many())


def test_a_check_runs_end_to_end_without_a_pool(empty_database, tmp_path):
    settings = make_settings(tmp_path, database_url=URL, serverless=True)
    with TestClient(create_app(settings)) as client:
        sheet = client.post(
            "/api/v1/facts/extract",
            json={"description": "Công ty phát hành trái phiếu 100 tỷ, báo cáo tài chính chưa kiểm toán."},
            headers=ACME,
        ).json()
        facts = {
            s["scenario"]: {f["name"]: f["value"] for f in s["facts"] if f["used_by_rules"]} for s in sheet["scenarios"]
        }
        verdict = client.post(
            "/api/v1/facts/verify", json={"extraction_id": sheet["extraction_id"], "facts": facts}, headers=ACME
        )
        assert verdict.status_code == 200, verdict.text
        audit_id = verdict.json()["audit_id"]
        listed = client.get("/api/v1/forensics/audit", params={"ids": audit_id}, headers=ACME).json()["items"]
        assert [item["id"] for item in listed] == [audit_id]
