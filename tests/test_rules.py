"""Rule catalogue, three-valued engine and the end-to-end answers the API documents."""

from __future__ import annotations

import re

import pytest

from api.schemas import CONTRACT_EXAMPLE, CONTRACT_EXAMPLE_VIOLATION, AuditResult
from forensics.config import LEGAL_DATA_DIR
from forensics.facts import FACT_MODELS, ScenarioType
from forensics.pipeline import AuditPipeline
from forensics.rules.catalog import ALL_CHECKS, RULES
from forensics.rules.engine import Status, evaluate
from forensics.semantic.parser import extract_bond, extract_data_protection
from tests.conftest import ACME, make_settings


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


@pytest.mark.parametrize("check", ALL_CHECKS, ids=lambda c: c.id)
def test_every_check_quotes_text_that_exists_in_legal_data(check):
    source = LEGAL_DATA_DIR / check.legal_file
    assert source.is_file(), f"{check.id} cites a missing file"
    assert _normalise(check.quote) in _normalise(source.read_text(encoding="utf-8-sig")), check.id
    assert check.citation, check.id


def test_check_ids_are_unique_and_every_scenario_has_rules():
    ids = [c.id for c in ALL_CHECKS]
    assert len(ids) == len(set(ids))
    assert set(RULES) == set(FACT_MODELS) == set(ScenarioType) - {ScenarioType.UNKNOWN}


@pytest.mark.parametrize("scenario", list(FACT_MODELS), ids=str)
def test_no_facts_is_never_compliant(scenario):
    assert evaluate(scenario, FACT_MODELS[scenario]()).status == Status.NEEDS_REVIEW


@pytest.fixture
def pipeline(tmp_path):
    return AuditPipeline(make_settings(tmp_path))


def test_late_tax_payment_is_a_sourced_violation(pipeline):
    out = pipeline.run("Công ty chậm nộp thuế 10 ngày.")
    assert out.scenario == "vn_tax_mgmt"
    assert out.status == "violation"
    assert [v["rule"] for v in out.violations] == ["TAX-LATE-PAYMENT"]
    assert out.violations[0]["legal_reference"] == "Điểm a khoản 1 Điều 26 Nghị định 252/2026/NĐ-CP"
    assert "10 ngày" in out.violations[0]["detail"]


def test_late_tax_payment_without_a_number_is_still_late(pipeline):
    assert pipeline.run("Doanh nghiệp nộp chậm tiền thuế quý 3.").status == "violation"


@pytest.mark.parametrize(
    "text",
    [
        "Công ty đề nghị hoàn thuế giá trị gia tăng 2 tỷ đồng.",  # no sourced refund rule in legal_data
        "Hệ thống lưu dữ liệu vân tay của nhân viên.",  # measures not stated
        "Công ty phát hành trái phiếu doanh nghiệp.",  # audit, investors, disclosure not stated
    ],
)
def test_texts_without_the_deciding_facts_need_review(pipeline, text):
    out = pipeline.run(text)
    assert out.status == "needs_review"
    assert not out.is_compliant


def test_missing_facts_are_returned_as_questions(pipeline):
    out = pipeline.run("Hệ thống lưu dữ liệu vân tay của nhân viên.")
    facts = {m["fact"] for m in out.missing_facts}
    assert {"has_access_control", "has_security_measures"} <= facts
    assert all(m["question"].endswith("?") for m in out.missing_facts)


def test_out_of_scope_text(pipeline):
    out = pipeline.run("Công ty muốn mở rộng sang Hàn Quốc.")
    assert (out.scenario, out.status) == ("unknown", "out_of_scope")


@pytest.mark.parametrize(
    ("text", "field", "value"),
    [
        ("Xử lý vân tay nhân viên, chưa có biện pháp bảo mật", "has_security_measures", False),
        ("Xử lý vân tay nhân viên, đã mã hóa AES-256", "has_security_measures", True),
        (
            "Chuyển 200.000 hồ sơ khách hàng ra nước ngoài, chưa đánh giá an ninh quốc gia",
            "national_security_assessed",
            False,
        ),
        ("Xử lý vân tay nhân viên, không phân quyền truy cập", "has_access_control", False),
        ("Xử lý vân tay nhân viên", "has_access_control", None),
    ],
)
def test_data_protection_negations(text, field, value):
    assert getattr(extract_data_protection(text.lower()), field) is value


def test_bond_facts_keep_unstated_requirements_open():
    facts = extract_bond("phát hành trái phiếu riêng lẻ 100 tỷ, chưa kiểm toán bctc")
    assert facts.has_audited_financials is False
    assert facts.professional_investors_only is None
    assert facts.disclosure_days is None


def test_openapi_example_matches_the_real_answer(client):
    documented = AuditResult.model_config["json_schema_extra"]["example"]
    body = client.post("/api/v1/audit", json={"description": CONTRACT_EXAMPLE}, headers=ACME).json()
    assert body["violations"] == [CONTRACT_EXAMPLE_VIOLATION] == documented["violations"]
    for key in ("scenario", "status", "is_compliant", "missing_facts", "extraction_mode", "confidence"):
        assert body[key] == documented[key], key
    assert body["explanation"].startswith(documented["explanation"].removesuffix(" ..."))


def test_every_explanation_carries_the_disclaimer(pipeline):
    from forensics.report import DISCLAIMER

    for text in ("Công ty chậm nộp thuế 10 ngày.", "Công ty muốn mở rộng sang Hàn Quốc.", CONTRACT_EXAMPLE):
        assert pipeline.run(text).explanation.endswith(DISCLAIMER)
