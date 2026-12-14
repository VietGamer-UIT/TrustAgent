from __future__ import annotations

from fastapi.testclient import TestClient

from api.app import create_app
from forensics.config import Settings
from tests.conftest import ACME, iter_routes, make_settings


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_reports_the_deployed_commit(tmp_path, monkeypatch):
    monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", "0123456789abcdef")
    with TestClient(create_app(make_settings(tmp_path))) as c:
        assert c.get("/health").json()["commit"] == "0123456"


def test_audit_returns_schema_without_llm_key(client):
    response = client.post(
        "/api/v1/audit", json={"description": "Công ty phát hành trái phiếu doanh nghiệp."}, headers=ACME
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "audit_id",
        "scenario",
        "status",
        "is_compliant",
        "violations",
        "missing_facts",
        "checks",
        "explanation",
        "extraction_mode",
        "confidence",
        "duration_ms",
        "facts_confirmed",
        "scenarios",
    }
    assert body["facts_confirmed"] is False and body["is_compliant"] is False
    assert body["extraction_mode"] == "keyword"
    assert body["scenario"] == "vn_bond"


def test_legacy_routes_hidden_by_default(tmp_path):
    paths = {p for p, _ in iter_routes(create_app(make_settings(tmp_path)))}
    assert "/api/v1/kiem-tra/upload" not in paths
    assert "/api/v1/tra-cuu-luat" not in paths


def test_legacy_routes_mount_with_flag(tmp_path):
    app = create_app(make_settings(tmp_path, enable_legacy_document_flow=True))
    paths = {p for p, _ in iter_routes(app)}
    assert {"/api/v1/kiem-tra/upload", "/api/v1/tra-cuu-luat"} <= paths
    assert "/api/v1/kiem-tra/chung-tu" not in paths


def test_audit_key_from_settings_is_enforced(tmp_path, monkeypatch):
    monkeypatch.delenv("TRUSTAGENT_API_KEYS", raising=False)
    # A key that only lives in .env reaches the app through Settings, never os.environ.
    env_file = tmp_path / ".env"
    env_file.write_text("TRUSTAGENT_API_KEYS=acme:supersecret-key-123\n", encoding="utf-8")
    settings = Settings(
        _env_file=env_file,
        trustagent_llm_extraction=False,
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'a.db').as_posix()}",
    )
    body = {"description": "Phát hành trái phiếu 100 tỷ, chưa kiểm toán BCTC"}
    with TestClient(create_app(settings)) as c:
        assert c.post("/api/v1/audit", json=body).status_code == 401
        assert c.post("/api/v1/audit", json=body, headers={"X-API-Key": "wrong"}).status_code == 401
        assert c.post("/api/v1/audit", json=body, headers={"X-API-Key": "supersecret-key-123"}).status_code == 200
