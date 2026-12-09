"""Two-step flow: the machine proposes a fact sheet with evidence, a person confirms it, Z3 decides.

Also: the one-step answer never says compliant, wrong keys are limited per address, names are redacted.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

import forensics.database.repository as repository_module
import forensics.semantic.parser as parser_module
from api.app import create_app
from forensics.pipeline import AuditPipeline
from forensics.privacy import redact_pii
from tests.conftest import ACME, BETA, KEYS, REPO_ROOT, make_settings

ERASED = (
    "Hệ thống chấm công lưu vân tay 2000 nhân viên, mã hóa đã bị xóa từ tháng trước, có phân quyền truy cập. "
    "Liên hệ ông Nguyễn Văn A qua số 0900000000."
)
GOLDEN = [
    json.loads(line)
    for line in (REPO_ROOT / "tests" / "fixtures" / "golden_cases.jsonl").read_text(encoding="utf-8").splitlines()
    if line.strip() and '"id"' in line
]


@pytest.fixture
def pipeline(tmp_path):
    return AuditPipeline(make_settings(tmp_path))


def extract(client: TestClient, text: str, headers: dict = ACME) -> dict:
    r = client.post("/api/v1/facts/extract", json={"description": text}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def machine_values(sheet: dict) -> dict:
    return {s["scenario"]: {f["name"]: f["value"] for f in s["facts"]} for s in sheet["scenarios"]}


def fact(sheet: dict, name: str) -> dict:
    return next(f for s in sheet["scenarios"] for f in s["facts"] if f["name"] == name)


def verify(client: TestClient, sheet: dict, facts: dict, headers: dict = ACME):
    return client.post(
        "/api/v1/facts/verify", json={"extraction_id": sheet["extraction_id"], "facts": facts}, headers=headers
    )


# ── Extract ───────────────────────────────────────────────────────────────


def test_every_fact_points_at_its_evidence_in_the_redacted_text(client):
    sheet = extract(client, ERASED)
    text = sheet["redacted_text"]
    assert "0900000000" not in text and "Nguyễn Văn A" not in text
    rows = [f for s in sheet["scenarios"] for f in s["facts"]]
    assert rows
    for row in rows:
        for ev in row["evidence"]:
            assert text[ev["start"] : ev["end"]] == ev["text"]
        assert row["status"] in {"stated", "not_stated", "uncertain"}
        assert row["label"] and row["source"] == "keyword"


def test_a_misread_safeguard_shows_the_words_that_mislead(client):
    sheet = extract(client, ERASED)
    row = fact(sheet, "has_security_measures")
    assert row["value"] is True and row["status"] == "stated" and row["used_by_rules"] is True
    assert any("mã hóa đã bị xóa" in ev["text"] for ev in row["evidence"])


def test_extract_stores_only_the_redacted_text(client, settings):
    extract(client, ERASED)
    db = sqlite3.connect(settings.database_url.split("///", 1)[1])
    stored = " ".join(str(v) for row in db.execute("SELECT * FROM fact_extractions") for v in row)
    assert "0900000000" not in stored and "Nguyễn Văn A" not in stored and "mã hóa đã bị xóa" in stored


def test_out_of_scope_text_has_no_fact_sheet(client):
    sheet = extract(client, "Công ty muốn mở rộng sang Hàn Quốc.")
    assert sheet["scenarios"] == []
    r = verify(client, sheet, {})
    assert r.status_code == 200 and r.json()["status"] == "out_of_scope"


# ── Verify ────────────────────────────────────────────────────────────────


def test_correcting_the_misread_row_gives_the_right_verdict_and_logs_the_change(client):
    sheet = extract(client, ERASED)
    facts = machine_values(sheet)
    facts["vn_data_protection"]["has_security_measures"] = False
    r = verify(client, sheet, facts)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "violation" and body["facts_confirmed"] is True
    assert [v["rule"] for v in body["violations"]] == ["DP-SECURITY"]
    assert body["changed_facts"] == [
        {
            "scenario": "vn_data_protection",
            "fact": "has_security_measures",
            "label": fact(sheet, "has_security_measures")["label"],
            "machine_value": True,
            "confirmed_value": False,
        }
    ]
    record = client.get(f"/api/v1/forensics/audit/{body['audit_id']}", headers=ACME).json()
    assert record["basis"] == "confirmed"
    assert record["confirmed_facts"]["vn_data_protection"]["has_security_measures"] is False
    assert record["machine_facts"][0]["facts"]["has_security_measures"]["value"] is True
    assert record["changed_facts"] == body["changed_facts"]
    assert "Nguyễn Văn A" not in record["user_input"]


def test_only_confirmed_facts_can_be_compliant(client):
    sheet = extract(client, "Ứng dụng lưu dữ liệu khuôn mặt khách hàng, đã mã hóa AES-256 và đã phân quyền truy cập.")
    body = verify(client, sheet, machine_values(sheet)).json()
    assert body["status"] == "compliant" and body["is_compliant"] is True and body["changed_facts"] == []


def test_a_fact_marked_unknown_is_a_question_not_compliant(client):
    sheet = extract(client, "Ứng dụng lưu dữ liệu khuôn mặt khách hàng, đã mã hóa AES-256 và đã phân quyền truy cập.")
    facts = machine_values(sheet)
    facts["vn_data_protection"]["has_security_measures"] = None
    body = verify(client, sheet, facts).json()
    assert body["status"] == "needs_review"
    assert "has_security_measures" in {m["fact"] for m in body["missing_facts"]}


@pytest.mark.parametrize(
    "change",
    [
        {"has_security_measures": "yes"},
        {"has_security_measures": 1},
        {"sensitive_subjects": True},
        {"sensitive_subjects": -5},
        {"sensitive_subjects": 2000.5},
        {"made_up_fact": True},
    ],
)
def test_wrong_types_and_unknown_facts_are_refused_without_using_up_the_sheet(client, change):
    sheet = extract(client, ERASED)
    facts = machine_values(sheet)
    facts["vn_data_protection"].update(change)
    assert verify(client, sheet, facts).status_code == 422
    assert verify(client, sheet, machine_values(sheet)).status_code == 200


def test_every_fact_in_play_must_be_answered_even_if_unknown(client):
    sheet = extract(client, ERASED)
    facts = machine_values(sheet)
    del facts["vn_data_protection"]["has_security_measures"]
    r = verify(client, sheet, facts)
    assert r.status_code == 422 and "biện pháp bảo mật" in r.json()["detail"]


@pytest.mark.parametrize("scenarios", [{}, {"vn_bond": {}}])
def test_the_confirmed_scenarios_must_be_those_extracted(client, scenarios):
    sheet = extract(client, ERASED)
    facts = machine_values(sheet) if scenarios else {}
    facts.update(scenarios)
    assert verify(client, sheet, facts).status_code == 422


def test_the_client_cannot_send_evidence_or_extra_fields(client):
    sheet = extract(client, ERASED)
    r = client.post(
        "/api/v1/facts/verify",
        json={"extraction_id": sheet["extraction_id"], "facts": machine_values(sheet), "evidence": []},
        headers=ACME,
    )
    assert r.status_code == 422


def test_a_sheet_is_used_once(client):
    sheet = extract(client, ERASED)
    assert verify(client, sheet, machine_values(sheet)).status_code == 200
    r = verify(client, sheet, machine_values(sheet))
    assert r.status_code == 409


def test_another_tenants_sheet_does_not_exist(client):
    sheet = extract(client, ERASED, ACME)
    r = verify(client, sheet, machine_values(sheet), BETA)
    assert r.status_code == 404
    unknown = {**sheet, "extraction_id": "00000000-0000-4000-8000-000000000000"}
    assert verify(client, unknown, machine_values(sheet), BETA).json()["detail"] == r.json()["detail"]
    assert verify(client, sheet, machine_values(sheet), ACME).status_code == 200


def test_an_expired_sheet_is_gone(client, monkeypatch):
    sheet = extract(client, ERASED)
    later = repository_module._now() + timedelta(minutes=31)
    monkeypatch.setattr(repository_module, "_now", lambda: later)
    assert verify(client, sheet, machine_values(sheet)).status_code == 404


# ── One step ──────────────────────────────────────────────────────────────


COMPLIANT_CASES = [c["text"] for c in GOLDEN if c["expected_status"] == "compliant"]


def test_one_step_never_answers_compliant(client):
    assert COMPLIANT_CASES
    for text in COMPLIANT_CASES:
        r = client.post("/api/v1/audit", json={"description": text}, headers=ACME)
        body = r.json()
        assert body["status"] == "needs_confirmation", text
        assert body["is_compliant"] is False and body["facts_confirmed"] is False
        assert body["scenarios"] and "TUÂN THỦ" not in body["explanation"]
        record = client.get(f"/api/v1/forensics/audit/{body['audit_id']}", headers=ACME).json()
        assert record["status"] == "needs_confirmation" and record["basis"] == "machine_read"


def test_one_step_still_reports_violations_with_the_fact_sheet(client):
    body = client.post(
        "/api/v1/audit", json={"description": ERASED.replace("mã hóa đã bị xóa", "chưa mã hóa")}, headers=ACME
    ).json()
    assert body["status"] == "violation"
    assert fact(body, "has_security_measures")["value"] is False


# ── LLM quotes ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("quote", "status", "evidence"),
    [("đã ký hợp đồng bảo mật", "stated", ["đã ký hợp đồng bảo mật"]), ("không có trong mô tả", "uncertain", [])],
)
def test_an_llm_fact_is_stated_only_when_its_quote_is_in_the_text(tmp_path, monkeypatch, quote, status, evidence):
    text = "Hệ thống lưu vân tay nhân viên, đã ký hợp đồng bảo mật, có phân quyền truy cập."
    answer = {
        "scenario_type": "vn_data_protection",
        "facts": {"has_security_measures": {"value": True, "quote": quote}},
        "confidence": 0.9,
    }
    monkeypatch.setattr(parser_module, "generate_json", lambda *a, **k: answer)
    pipeline = AuditPipeline(make_settings(tmp_path, trustagent_llm_extraction=True, gemini_api_key="test-key"))
    sheet = pipeline.extract(text)
    row = next(f for r in sheet.readings for f in r.facts if f.name == "has_security_measures")
    assert row.source == "llm" and row.status == status and [e.text for e in row.evidence] == evidence


# ── Wrong keys per address ────────────────────────────────────────────────


def test_wrong_keys_lock_out_that_address_only(tmp_path):
    app = create_app(make_settings(tmp_path, failed_key_limit_per_minute=3, trusted_proxy_hops=1))
    attacker, user = {"X-Forwarded-For": "203.0.113.7"}, {"X-Forwarded-For": "198.51.100.2"}
    with TestClient(app) as c:
        for _ in range(3):
            assert c.get("/api/v1/forensics/audit", headers={**attacker, "X-API-Key": "wrong"}).status_code == 401
        locked = c.get("/api/v1/forensics/audit", headers={**attacker, "X-API-Key": KEYS["acme"]})
        assert locked.status_code == 429 and int(locked.headers["Retry-After"]) > 0
        assert c.get("/api/v1/forensics/audit", headers={**user, **ACME}).status_code == 200


def test_a_forged_forwarded_for_does_not_escape_the_lockout(tmp_path):
    app = create_app(make_settings(tmp_path, failed_key_limit_per_minute=3, trusted_proxy_hops=1))
    with TestClient(app) as c:
        for i in range(4):
            # The client sends its own X-Forwarded-For; the proxy appends the real address after it.
            headers = {"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.7", "X-API-Key": "wrong"}
            status = c.get("/api/v1/forensics/audit", headers=headers).status_code
        assert status == 429


def test_without_trusted_proxies_the_header_is_ignored(tmp_path):
    app = create_app(make_settings(tmp_path, failed_key_limit_per_minute=2))
    with TestClient(app) as c:
        for i in range(2):
            c.get("/api/v1/forensics/audit", headers={"X-Forwarded-For": f"10.0.0.{i}", "X-API-Key": "wrong"})
        assert c.get("/api/v1/forensics/audit", headers={"X-Forwarded-For": "10.0.0.9", **ACME}).status_code == 429


# ── Names ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Ông Nguyễn Văn A ký hợp đồng.", "Nguyễn Văn A"),
        ("Bà Trần Thị B là kế toán trưởng.", "Trần Thị B"),
        ("anh Minh phụ trách hồ sơ", "Minh"),
        ("Chị Lan gửi báo cáo", "Lan"),
        ("khách hàng Lê Văn C yêu cầu xóa dữ liệu", "Lê Văn C"),
        ("Họ tên: Phạm D", "Phạm D"),
        ("Họ và tên: Hoàng Văn E", "Hoàng Văn E"),
    ],
)
def test_names_after_a_label_are_redacted(text, name):
    assert name not in redact_pii(text)


@pytest.mark.parametrize(
    "text", ["chuyển dữ liệu khách hàng sang Anh và Pháp", "dữ liệu khách hàng Hàn Quốc", "khách hàng của công ty"]
)
def test_places_and_ordinary_words_stay(text):
    assert redact_pii(text) == text


def test_name_redaction_changes_no_golden_verdict(pipeline):
    for case in GOLDEN:
        assert pipeline.run(redact_pii(case["text"])).status == pipeline.run(case["text"]).status, case["id"]


# ── Step B review fixes ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "deciding"),
    [
        (
            "Hợp đồng cung cấp dịch vụ phần mềm trị giá 500 triệu VNĐ. Điều khoản phạt vi phạm được ghi là 60 triệu VNĐ.",
            "contract_value_vnd",
        ),
        ("Hợp đồng mua bán trị giá 1 tỷ, phạt 5% giá trị phần nghĩa vụ bị vi phạm.", "penalty_percent_of_breached"),
    ],
)
def test_facts_tied_by_an_axiom_are_used_by_rules(client, text, deciding):
    sheet = extract(client, text)
    assert fact(sheet, deciding)["used_by_rules"] is True
    full = verify(client, sheet, machine_values(sheet)).json()
    again = extract(client, text)
    in_play = {
        s["scenario"]: {f["name"]: f["value"] for f in s["facts"] if f["used_by_rules"]} for s in again["scenarios"]
    }
    only_in_play = verify(client, again, in_play).json()
    assert only_in_play["status"] == full["status"]
    assert only_in_play["changed_facts"] == []


def test_wrong_key_memory_is_swept(tmp_path):
    from api.security import RateLimiter

    limiter = RateLimiter(3)
    for i in range(3000):
        limiter.record(f"198.51.100.{i}", now=1000.0)
    limiter.record("203.0.113.1", now=1000.0 + 61)
    assert len(limiter) == 1


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Họ và tên: NGUYỄN VĂN AN, nộp thuế trễ 10 ngày.", "NGUYỄN VĂN AN"),
        ("Ông NGUYỄN VĂN AN cho biết", "NGUYỄN VĂN AN"),
        ("Họ tên:Nguyễn Văn An.", "Nguyễn Văn An"),
    ],
)
def test_capitalised_and_unspaced_names_are_redacted(text, name):
    assert name not in redact_pii(text)


@pytest.mark.parametrize(
    "text", ["Danh sách khách hàng\nDữ liệu được mã hóa.", "Chi nhánh Bà Rịa - Vũng Tàu lưu dữ liệu khách hàng."]
)
def test_redaction_stays_on_the_line_and_keeps_bà_rịa(text):
    assert redact_pii(text) == text


def test_decomposed_diacritics_read_like_composed(client):
    import unicodedata

    text = "Hệ thống chấm công xử lý dữ liệu vân tay của 2.000 nhân viên, chưa phân quyền truy cập và chưa mã hóa."
    sheet = extract(client, unicodedata.normalize("NFD", text))
    assert [s["scenario"] for s in sheet["scenarios"]] == ["vn_data_protection"]
    assert fact(sheet, "has_access_control")["value"] is False


@pytest.mark.parametrize("quote", [".", "có", "  "])
def test_a_one_word_llm_quote_is_no_evidence(tmp_path, monkeypatch, quote):
    answer = {
        "scenario_type": "vn_data_protection",
        "facts": {"has_security_measures": {"value": True, "quote": quote}},
        "confidence": 0.9,
    }
    monkeypatch.setattr(parser_module, "generate_json", lambda *a, **k: answer)
    pipeline = AuditPipeline(make_settings(tmp_path, trustagent_llm_extraction=True, gemini_api_key="test-key"))
    sheet = pipeline.extract("Hệ thống lưu vân tay nhân viên, có phân quyền truy cập.")
    row = next(f for r in sheet.readings for f in r.facts if f.name == "has_security_measures")
    assert row.status == "uncertain" and row.evidence == ()


def test_a_person_can_add_an_area_the_reader_missed(client):
    text = "Bên mình phát hành TP riêng lẻ, sổ sách năm ngoái kiểm toán xong rồi, bán cho cả khách lẻ không chuyên."
    assert extract(client, text)["scenarios"] == []
    r = client.post("/api/v1/facts/extract", json={"description": text, "scenarios": ["vn_bond"]}, headers=ACME)
    assert [s["scenario"] for s in r.json()["scenarios"]] == ["vn_bond"]
    bad = client.post("/api/v1/facts/extract", json={"description": text, "scenarios": ["unknown"]}, headers=ACME)
    assert bad.status_code == 422


def test_the_ui_knows_every_status_the_api_can_return():
    from typing import get_args

    from api.schemas import AnyStatus

    ui = (REPO_ROOT / "Frontend" / "lib" / "api.ts").read_text(encoding="utf-8")
    line = next(x for x in ui.splitlines() if x.startswith("export type AuditStatus"))
    assert {s for s in get_args(AnyStatus) if f"'{s}'" not in line} == set()


# ── Step B review round 2 / step C review ─────────────────────────────────


def test_a_fact_left_out_is_unknown_even_when_a_changed_trigger_brings_its_rule_into_play(client):
    text = "Doanh nghiệp chuyển dữ liệu quan trọng ra nước ngoài, đã đánh giá tác động; kết quả đánh giá đạt đã bị thu hồi."
    sheet = extract(client, text)
    assert fact(sheet, "core_result_passed")["used_by_rules"] is False
    sent = {
        s["scenario"]: {f["name"]: f["value"] for f in s["facts"] if f["used_by_rules"]} for s in sheet["scenarios"]
    }
    sent["vn_data_law"]["is_core_data"] = True
    body = verify(client, sheet, sent).json()
    assert body["status"] != "compliant"
    assert "core_result_passed" in {m["fact"] for m in body["missing_facts"]}
    assert [c["fact"] for c in body["changed_facts"]] == ["is_core_data"]
    record = client.get(f"/api/v1/forensics/audit/{body['audit_id']}", headers=ACME).json()
    assert record["confirmed_facts"]["vn_data_law"]["core_result_passed"] is None


def test_a_qualifier_in_the_next_sentence_is_in_the_evidence(client):
    text = "Hệ thống lưu vân tay nhân viên, có mã hóa, có phân quyền truy cập. Cả hai biện pháp này đều đã bị gỡ bỏ."
    sheet = extract(client, text)
    for name in ("has_security_measures", "has_access_control"):
        assert any("đều đã bị gỡ bỏ" in e["text"] for e in fact(sheet, name)["evidence"]), name


@pytest.mark.parametrize("text", ["Danh sách khách hàng VIP được mã hóa.", "anh IT phụ trách phân quyền truy cập"])
def test_one_all_caps_word_after_a_label_is_an_acronym(text):
    assert redact_pii(text) == text


# --- step E: the verdict screen quotes the law ---


def test_every_violation_carries_the_verbatim_legal_text(client):
    from forensics.rules.catalog import RULES

    quotes = {c.id: c.quote for rules in RULES.values() for c in rules.checks}
    sheet = extract(client, ERASED)
    facts = machine_values(sheet)
    facts["vn_data_protection"]["has_security_measures"] = False
    body = verify(client, sheet, facts).json()
    assert body["violations"] and all(v["quote"] == quotes[v["rule"]] for v in body["violations"])
    record = client.get(f"/api/v1/forensics/audit/{body['audit_id']}", headers=ACME).json()
    assert record["violations"] == body["violations"]


def test_the_old_one_step_ui_route_is_gone(client):
    r = client.post("/api/v1/forensics/verify", json={"user_input": ERASED}, headers=ACME)
    assert r.status_code in (404, 405)


@pytest.mark.parametrize(
    "text,kept,gone",
    [
        ("Liên hệ chị HOA để lấy hồ sơ.", "Liên hệ chị", "HOA"),
        ("Gửi cho anh NAM bản sao.", "Gửi cho anh", "NAM"),
        ("Bà LAN Nguyễn ký hợp đồng.", "ký hợp đồng", "LAN"),
        ("Khách hàng VIP Nguyễn Văn Bình đã đồng ý.", "Khách hàng VIP", "Bình"),
        ("Ông Nguyễn VĂN AN là giám đốc.", "là giám đốc", "VĂN AN"),
        ("anh IT Trần Văn Bình phụ trách.", "anh IT", "Trần"),
    ],
)
def test_all_caps_and_mixed_names_after_a_label_are_redacted(text, kept, gone):
    out = redact_pii(text)
    assert kept in out and gone not in out.replace("[NAME]", ""), out


def test_only_facts_the_verdict_still_depends_on_need_an_answer(client):
    erased = extract(client, ERASED)
    # Nothing goes abroad, so the head counts of the cross-border check cannot change the verdict.
    assert fact(erased, "basic_subjects")["used_by_rules"] is True
    assert fact(erased, "basic_subjects")["needs_answer"] is False
    assert not any(f["needs_answer"] for s in erased["scenarios"] for f in s["facts"])
    unclear = extract(client, "Công ty lưu dữ liệu khuôn mặt của khách hàng để mở cửa văn phòng.")
    asked = {f["name"] for s in unclear["scenarios"] for f in s["facts"] if f["needs_answer"]}
    assert {"has_security_measures", "has_access_control"} <= asked
    assert all(fact(unclear, n)["value"] is None and fact(unclear, n)["used_by_rules"] for n in asked)


def test_log_times_carry_their_time_zone(client):
    client.post("/api/v1/audit", json={"description": ERASED}, headers=ACME)
    stamp = client.get("/api/v1/forensics/audit", headers=ACME).json()["items"][0]["created_at"]
    assert stamp.endswith(("Z", "+00:00")), stamp


def test_a_whole_number_for_a_decimal_fact_is_the_same_value(client):
    # A browser serialises 5.0 as 5.
    sheet = extract(client, "Hợp đồng mua bán trị giá 1 tỷ, phạt 5% giá trị phần nghĩa vụ bị vi phạm.")
    facts = machine_values(sheet)
    assert facts["vn_contract_penalty"]["penalty_percent_of_breached"] == 5.0
    sent = json.loads(json.dumps(facts).replace("5.0", "5"))
    r = verify(client, sheet, sent)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "compliant" and r.json()["changed_facts"] == []


@pytest.mark.parametrize(
    "text,kept",
    [
        ("Vân tay của khách hàng CHƯA được mã hóa.", "CHƯA được mã hóa"),
        ("Dữ liệu của khách hàng KHÔNG chuyển ra nước ngoài.", "KHÔNG chuyển"),
        ("Hồ sơ của khách hàng ĐÃ BỊ XÓA mã hóa.", "ĐÃ BỊ XÓA"),
    ],
)
def test_words_written_in_caps_for_emphasis_are_not_names(text, kept):
    assert kept in redact_pii(text)


def test_a_caps_negation_after_a_label_still_decides_the_verdict(client):
    sheet = extract(
        client,
        "Hệ thống chấm công lưu vân tay của khách hàng CHƯA được mã hóa, đã phân quyền truy cập, không chuyển ra "
        "nước ngoài.",
    )
    assert fact(sheet, "has_security_measures")["value"] is not True


@pytest.mark.parametrize("text,gone", [("ÔNG Nguyễn Văn An gọi tới.", "Nguyễn"), ("BÀ Trần Thị Hoa ký.", "Trần")])
def test_an_upper_case_label_still_hides_the_name(text, gone):
    assert gone not in redact_pii(text)


@pytest.mark.parametrize(
    "text,gone",
    [
        ("Ông Từ Văn An gọi tới.", "Văn An"),
        ("Bà Từ Thị Hoa ký hợp đồng.", "Thị Hoa"),
        ("Khách hàng Từ Minh Đức đồng ý.", "Minh Đức"),
        ("Họ và tên: TỪ VĂN AN", "VĂN AN"),
        ("Ông Đỗ Văn Có gọi tới.", "Có"),
        ("Anh Tạ Thì ký.", "Thì"),
    ],
)
def test_a_surname_that_is_also_a_common_word_is_still_hidden(text, gone):
    assert gone not in redact_pii(text), redact_pii(text)


@pytest.mark.parametrize(
    "text,kept",
    [
        (
            "CÔNG TY LƯU DỮ LIỆU CÁ NHÂN CƠ BẢN KHÁCH HÀNG CHUYỂN SANG NHẬT BẢN, ĐÃ NỘP HỒ SƠ ĐÁNH GIÁ TÁC ĐỘNG "
            "SAU 90 NGÀY.",
            "CHUYỂN SANG NHẬT BẢN",
        ),
        ("HỆ THỐNG LƯU VÂN TAY CỦA KHÁCH HÀNG MÃ HÓA ĐẦY ĐỦ.", "MÃ HÓA ĐẦY ĐỦ"),
        ("ANH CHUYỂN DỮ LIỆU SANG NHẬT.", "CHUYỂN DỮ LIỆU"),
    ],
)
def test_text_written_all_in_caps_keeps_its_words_after_a_label(text, kept):
    assert kept in redact_pii(text), redact_pii(text)


def test_each_open_question_names_its_area_when_a_text_covers_several(client):
    sheet = extract(
        client,
        "Hợp đồng cung cấp dịch vụ trị giá 500 triệu đồng, phạt vi phạm 60 triệu đồng. Hệ thống chấm công lưu vân tay "
        "nhân viên, có mã hóa, có phân quyền truy cập.",
    )
    assert {s["scenario"] for s in sheet["scenarios"]} >= {"vn_data_protection", "vn_contract_penalty"}
    sent = {
        s["scenario"]: {f["name"]: f["value"] for f in s["facts"] if f["used_by_rules"]} for s in sheet["scenarios"]
    }
    sent["vn_data_protection"]["is_cross_border"] = True
    body = verify(client, sheet, sent).json()
    areas = {m["fact"]: m["scenario"] for m in body["missing_facts"]}
    assert areas.get("dossier_days") == "vn_data_protection", body["missing_facts"]
