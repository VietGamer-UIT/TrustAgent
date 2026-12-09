"""Phase-2 security behaviour: auth on every route, tenant isolation, redaction, limits, errors."""

from __future__ import annotations

import logging
import re
import time

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from tests.conftest import ACME, BETA, iter_routes, make_settings

FAKE_CCCD = "079203001234"
FAKE_PHONE = "0912345678"
FAKE_EMAIL = "nguyen.van.a@example.com"
PII_TEXT = (
    f"Công ty phát hành trái phiếu 100 tỷ, chưa kiểm toán BCTC. Liên hệ {FAKE_PHONE}, "
    f"CCCD {FAKE_CCCD}, email {FAKE_EMAIL}, STK 0123456789012"
)
BOND = "Phát hành trái phiếu 100 tỷ, chưa kiểm toán BCTC"

# Routes reachable without a key. Docs only outside production.
PUBLIC = {"/health"}
DEV_DOCS = {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)


@pytest.mark.parametrize("legacy", [False, True])
def test_every_route_needs_a_valid_key(tmp_path, legacy):
    # Many wrong keys from one client on purpose; the per-address lockout has its own tests.
    app = create_app(make_settings(tmp_path, enable_legacy_document_flow=legacy, failed_key_limit_per_minute=0))
    checked = 0
    with TestClient(app) as c:
        for path, methods in iter_routes(app):
            if path in PUBLIC or path in DEV_DOCS:
                continue
            for method in methods - {"HEAD", "OPTIONS"}:
                for headers in ({}, {"X-API-Key": "wrong"}, {"X-API-Key": ""}):
                    r = c.request(method, _concrete(path), headers=headers, json={})
                    assert r.status_code == 401, (method, path, headers, r.status_code)
                checked += 1
    assert checked >= 4


def test_valid_key_passes_auth(client):
    r = client.post("/api/v1/forensics/verify", json={"user_input": BOND}, headers=ACME)
    assert r.status_code == 200


def test_unknown_path_without_key_is_401_not_404(client):
    assert client.get("/api/v1/nope").status_code == 401


def test_production_without_keys_refuses_to_start(tmp_path):
    with pytest.raises(RuntimeError):
        create_app(make_settings(tmp_path, app_env="production", trustagent_api_keys=""))


def test_dev_without_keys_needs_explicit_opt_in(tmp_path):
    with pytest.raises(RuntimeError):
        create_app(make_settings(tmp_path, trustagent_api_keys=""))
    app = create_app(make_settings(tmp_path, trustagent_api_keys="", allow_insecure_dev=True))
    with TestClient(app) as c:
        assert c.post("/api/v1/forensics/verify", json={"user_input": BOND}).status_code == 200


def test_insecure_dev_flag_is_rejected_in_production(tmp_path):
    with pytest.raises(RuntimeError):
        create_app(make_settings(tmp_path, app_env="production", allow_insecure_dev=True))


def test_malformed_key_list_refuses_to_start(tmp_path):
    for bad in (
        "justakey",
        "acme:",
        ":key-long-enough-123",
        "acme:short",
        "bad tenant:key-long-enough-123",
        "a:dup-key-0123456789,b:dup-key-0123456789",
    ):
        with pytest.raises((RuntimeError, ValueError)):
            create_app(make_settings(tmp_path, trustagent_api_keys=bad))


def test_docs_hidden_in_production(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, app_env="production"))) as c:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert c.get(path, headers=ACME).status_code == 404
            assert c.get(path).status_code == 404
        assert c.get("/health").status_code == 200


def test_docs_public_in_dev(client):
    assert client.get("/openapi.json").status_code == 200


# --- audit log: tenant isolation and redaction -------------------------------------------


def test_each_tenant_reads_only_its_own_audit_log(client):
    a = client.post("/api/v1/forensics/verify", json={"user_input": BOND}, headers=ACME).json()["audit_id"]
    b = client.post("/api/v1/audit", json={"description": BOND}, headers=BETA).json()["audit_id"]

    acme_items = client.get("/api/v1/forensics/audit", headers=ACME).json()
    beta_items = client.get("/api/v1/forensics/audit", headers=BETA).json()
    assert [i["id"] for i in acme_items["items"]] == [a]
    assert [i["id"] for i in beta_items["items"]] == [b]
    assert acme_items["total"] == 1 and beta_items["total"] == 1

    assert client.get(f"/api/v1/forensics/audit/{a}", headers=ACME).status_code == 200
    assert client.get(f"/api/v1/forensics/audit/{a}", headers=BETA).status_code == 404


def test_audit_log_stores_redacted_input(client):
    audit_id = client.post("/api/v1/forensics/verify", json={"user_input": PII_TEXT}, headers=ACME).json()["audit_id"]
    stored = client.get(f"/api/v1/forensics/audit/{audit_id}", headers=ACME).json()["user_input"]
    for secret in (FAKE_CCCD, FAKE_PHONE, FAKE_EMAIL, "0123456789012"):
        assert secret not in stored
    assert "trái phiếu" in stored


def test_logs_never_contain_raw_input(client, caplog):
    caplog.set_level(logging.DEBUG)
    client.post("/api/v1/forensics/verify", json={"user_input": PII_TEXT}, headers=ACME)
    client.post("/api/v1/audit", json={"description": PII_TEXT}, headers=ACME)
    # Identifiers are redacted before anything else sees the text, so no logger at any level has them.
    everything = "\n".join(r.getMessage() for r in caplog.records)
    for secret in (FAKE_CCCD, FAKE_PHONE, FAKE_EMAIL):
        assert secret not in everything
    # INFO and above, and our own code at any level, never print the input text itself.
    ours = ("api", "forensics", "legacy", "main")
    visible = "\n".join(
        r.getMessage() for r in caplog.records if r.levelno >= logging.INFO or r.name.split(".")[0] in ours
    )
    assert "trái phiếu 100 tỷ" not in visible


# --- errors, headers, CORS -------------------------------------------------------------------


def test_internal_error_returns_generic_message_and_request_id(tmp_path, caplog):
    app = create_app(make_settings(tmp_path))

    def boom(text):
        raise ValueError(f"secret detail {FAKE_CCCD}")

    app.state.pipeline.one_step = boom
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post("/api/v1/forensics/verify", json={"user_input": BOND}, headers=ACME)
    assert r.status_code == 500
    body = r.json()
    assert set(body) == {"detail", "request_id"}
    assert "secret detail" not in r.text and "Traceback" not in r.text and FAKE_CCCD not in r.text
    assert r.headers["X-Request-ID"] == body["request_id"]


def test_security_headers_on_every_response(client):
    for r in (client.get("/health"), client.get("/api/v1/forensics/audit")):
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"
        assert r.headers["Referrer-Policy"] == "no-referrer"
        assert r.headers["Cache-Control"] == "no-store"
        assert r.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
        assert r.headers["X-Request-ID"]


def test_cors_only_for_configured_origins(tmp_path):
    app = create_app(make_settings(tmp_path, cors_origins="https://ui.example.vn"))
    with TestClient(app) as c:
        good = c.options(
            "/api/v1/audit",
            headers={"Origin": "https://ui.example.vn", "Access-Control-Request-Method": "POST"},
        )
        evil = c.get("/health", headers={"Origin": "https://evil.example"})
    assert good.headers.get("access-control-allow-origin") == "https://ui.example.vn"
    assert "access-control-allow-origin" not in evil.headers


def test_no_cors_by_default(client):
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


# --- limits and timeouts ------------------------------------------------------------------


def test_oversized_body_is_rejected(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, max_request_bytes=1024))) as c:
        r = c.post(
            "/api/v1/forensics/verify", content=b"x" * 5000, headers={**ACME, "Content-Type": "application/json"}
        )
    assert r.status_code == 413


def test_oversized_chunked_body_is_rejected(tmp_path):
    def chunks():
        for _ in range(10):
            yield b"x" * 512

    with TestClient(create_app(make_settings(tmp_path, max_request_bytes=1024))) as c:
        r = c.post("/api/v1/forensics/verify", content=chunks(), headers={**ACME, "Content-Type": "application/json"})
    assert r.status_code == 413


def test_rate_limit_per_key(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, rate_limit_per_minute=3))) as c:
        codes = [c.get("/api/v1/forensics/audit", headers=ACME).status_code for _ in range(4)]
        other = c.get("/api/v1/forensics/audit", headers=BETA).status_code
    assert codes == [200, 200, 200, 429]
    assert other == 200


def test_slow_pipeline_times_out(tmp_path):
    app = create_app(make_settings(tmp_path, request_timeout_s=0.2))

    def slow(text):
        time.sleep(2)

    app.state.pipeline.one_step = slow
    with TestClient(app) as c:
        r = c.post("/api/v1/forensics/verify", json={"user_input": BOND}, headers=ACME)
    assert r.status_code == 504


def test_swagger_ui_keeps_working_in_development(client):
    r = client.get("/docs")
    assert r.status_code == 200
    assert "Content-Security-Policy" not in r.headers
