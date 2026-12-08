"""Legacy upload hardening: server-side names, size and type limits, temp files removed."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import legacy.routes
from api.app import create_app
from tests.conftest import ACME, make_settings

XML = b"<HDon><DLHDon><TTChung><SHDon>1</SHDon></TTChung></DLHDon></HDon>"


@pytest.fixture
def seen_paths(monkeypatch):
    paths: list[str] = []

    async def fake_flow(incident_id, evidence_paths):
        for p in evidence_paths:
            assert Path(p).is_file()
            paths.append(p)
        return {"ma_phien": incident_id}

    monkeypatch.setattr(legacy.routes, "run_document_flow", fake_flow)
    return paths


@pytest.fixture
def client(tmp_path):
    app = create_app(make_settings(tmp_path, enable_legacy_document_flow=True, upload_max_bytes=2048))
    with TestClient(app) as c:
        yield c


def upload(client, name, data, mime="application/xml"):
    return client.post("/api/v1/kiem-tra/upload", files={"file": (name, data, mime)}, headers=ACME)


@pytest.mark.parametrize("name", ["../../evil.xml", "..\\..\\evil.xml", "/etc/passwd.xml", "a b;rm -rf.xml"])
def test_user_filename_never_reaches_the_save_path(client, seen_paths, name):
    r = upload(client, name, XML)
    assert r.status_code == 200
    saved = Path(seen_paths[-1])
    assert saved.name not in name and "evil" not in str(saved) and "passwd" not in str(saved)
    assert saved.suffix == ".xml"
    assert not saved.exists()  # removed after the request


def test_query_param_cannot_choose_the_session_id(client, seen_paths):
    r = client.post(
        "/api/v1/kiem-tra/upload?ma_phien=../../x", files={"file": ("a.xml", XML, "application/xml")}, headers=ACME
    )
    assert r.status_code == 200
    assert r.json()["ma_phien"] != "../../x"
    assert ".." not in seen_paths[-1]


def test_too_large_upload_is_rejected(client, seen_paths):
    r = upload(client, "a.xml", b"<a>" + b"x" * 4096 + b"</a>")
    assert r.status_code == 413
    assert seen_paths == []


@pytest.mark.parametrize(
    ("name", "mime"),
    [
        ("a.exe", "application/xml"),
        ("a.xml", "application/x-msdownload"),
        ("a.pdf", "application/pdf"),
        ("a", "text/xml"),
    ],
)
def test_wrong_type_is_rejected(client, seen_paths, name, mime):
    r = upload(client, name, XML, mime)
    assert r.status_code == 415
    assert seen_paths == []


def test_temp_file_removed_when_flow_fails(tmp_path, monkeypatch):
    seen: list[str] = []

    async def failing_flow(incident_id, evidence_paths):
        seen.extend(evidence_paths)
        raise RuntimeError("boom")

    monkeypatch.setattr(legacy.routes, "run_document_flow", failing_flow)
    app = create_app(make_settings(tmp_path, enable_legacy_document_flow=True))
    with TestClient(app, raise_server_exceptions=False) as c:
        r = upload(c, "a.xml", XML)
    assert r.status_code == 500
    assert seen and not Path(seen[0]).exists()


def test_legal_lookup_runs_off_the_event_loop_with_the_request_timeout(tmp_path, monkeypatch):
    def slow_lookup(query, settings):
        time.sleep(2)
        return "answer", "context"

    monkeypatch.setattr(legacy.routes, "answer_legal_question", slow_lookup)
    app = create_app(make_settings(tmp_path, enable_legacy_document_flow=True, request_timeout_s=0.3))
    with TestClient(app) as c:
        started = time.perf_counter()
        r = c.post("/api/v1/tra-cuu-luat", json={"query": "thời hạn thông báo sự cố"}, headers=ACME)
        assert r.status_code == 504
        assert time.perf_counter() - started < 1.5


def test_upload_accepts_xml_mime_with_parameters(client, seen_paths):
    files = {"file": ("hd.xml", b"<HDon/>", "text/xml; charset=utf-8")}
    assert client.post("/api/v1/kiem-tra/upload", files=files, headers=ACME).status_code == 200


def test_upload_flow_runs_off_the_event_loop_with_the_request_timeout(tmp_path, monkeypatch):
    # The real flow parses XML synchronously inside async functions; this stands in for it.
    async def blocking_flow(incident_id, evidence_paths):
        time.sleep(2)
        return {"ok": True}

    monkeypatch.setattr(legacy.routes, "run_document_flow", blocking_flow)
    app = create_app(make_settings(tmp_path, enable_legacy_document_flow=True, request_timeout_s=0.3))
    with TestClient(app) as c:
        started = time.perf_counter()
        r = upload(c, "a.xml", XML)
        assert r.status_code == 504
        assert time.perf_counter() - started < 1.5


def test_invoice_check_keeps_file_data_out_of_logs(tmp_path, caplog):
    from legacy.invoice_core import process_invoice

    path = tmp_path / "hd.xml"
    path.write_text(
        "<HDon><KHHDon>C26TAA</KHHDon><SHDon>98765431</SHDon><NLap>khong-phai-ngay</NLap></HDon>", encoding="utf-8"
    )
    with caplog.at_level("INFO"):
        process_invoice(str(path))
    logged = " ".join(r.getMessage() for r in caplog.records if r.levelno >= 20)
    assert "98765431" not in logged and "khong-phai-ngay" not in logged
