from __future__ import annotations

from api.app import create_app
from tests.conftest import iter_routes, make_settings


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_audit_returns_schema_without_llm_key(client):
    response = client.post("/api/v1/audit", json={"description": "Công ty phát hành trái phiếu doanh nghiệp."})
    assert response.status_code == 200
    body = response.json()
    assert set(body) >= {
        "audit_id",
        "is_compliant",
        "z3_status",
        "scenario",
        "violations",
        "explanation",
        "extraction_mode",
        "duration_ms",
    }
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
