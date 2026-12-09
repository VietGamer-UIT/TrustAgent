"""Sentences that once produced a wrong verdict. Each one comes from a review repro; none may come back."""

from __future__ import annotations

import pytest

from forensics.facts import ContractPenaltyFacts, ScenarioType
from forensics.pipeline import AuditPipeline
from forensics.rules.engine import evaluate
from forensics.semantic.parser import extract_contract_penalty, extract_data_protection
from tests.conftest import make_settings


@pytest.fixture
def pipeline(tmp_path):
    return AuditPipeline(make_settings(tmp_path))


def rules(out) -> set[str]:
    return {v["rule"] for v in out.violations}


def test_a_stated_late_payment_beats_on_time_wording(pipeline):
    out = pipeline.run("Công ty nộp thuế đúng hạn. Riêng thuế GTGT tháng 5 nộp trễ.")
    assert out.status == "violation"
    assert rules(out) == {"TAX-LATE-PAYMENT"}


def test_late_payment_after_the_deadline_wording(pipeline):
    out = pipeline.run("Thuế GTGT tháng 3 nộp sau thời hạn 15 ngày.")
    assert out.status == "violation"
    assert rules(out) == {"TAX-LATE-PAYMENT"}


def test_negation_after_the_keyword(pipeline):
    out = pipeline.run("Ứng dụng xử lý vân tay; phân quyền truy cập: chưa; mã hóa: có.")
    assert out.status == "violation"
    assert "DP-ACCESS" in rules(out)


@pytest.mark.parametrize(
    "text",
    [
        "Ứng dụng xử lý vân tay khách hàng, không chỉ phân quyền truy cập mà còn mã hóa dữ liệu.",
        "Ứng dụng xử lý vân tay, không ai ngoài admin có quyền truy cập, dữ liệu được mã hóa.",
    ],
)
def test_wording_that_only_looks_negated(pipeline, text):
    assert "DP-ACCESS" not in rules(pipeline.run(text))


def test_a_negation_of_the_next_word_does_not_negate_the_keyword():
    facts = extract_data_protection("dữ liệu vân tay được mã hóa không đầy đủ")
    assert facts.has_security_measures is False
    # The negation belongs to "cho ... xem"; it must never read as "no access control". Unsure is allowed.
    facts = extract_data_protection("ứng dụng có phân quyền không cho nhân viên xem vân tay")
    assert facts.has_access_control is not False


@pytest.mark.parametrize(
    "text",
    [
        "Ứng dụng thu thập vân tay khách hàng, đã phân quyền và mã hóa. Dữ liệu được sao lưu sang máy chủ ở Mỹ.",
        "Ứng dụng thu thập vân tay khách hàng, đã phân quyền và mã hóa, gửi dữ liệu cho đối tác Trung Quốc xử lý.",
    ],
)
def test_a_named_foreign_country_is_a_cross_border_transfer(pipeline, text):
    assert extract_data_protection(text.lower()).is_cross_border is True
    assert pipeline.run(text).status != "compliant"


def test_a_vietnamese_word_that_contains_a_country_name_is_not_a_transfer():
    assert extract_data_protection("ứng dụng bán mỹ phẩm lưu vân tay khách hàng").is_cross_border is False


def test_convertible_bonds_sold_to_retail_investors(pipeline):
    out = pipeline.run(
        "Công ty phát hành trái phiếu chuyển đổi riêng lẻ cho nhà đầu tư cá nhân, đã kiểm toán, công bố kết quả "
        "sau 5 ngày."
    )
    assert out.status == "violation"
    assert rules(out) == {"BOND-CONVERTIBLE-INVESTORS"}


def test_convertible_bonds_sold_to_strategic_investors(pipeline):
    out = pipeline.run(
        "Công ty phát hành trái phiếu chuyển đổi riêng lẻ cho nhà đầu tư chiến lược, đã kiểm toán, công bố kết quả "
        "sau 5 ngày."
    )
    assert "BOND-CONVERTIBLE-INVESTORS" not in rules(out)


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        (
            "Hợp đồng xử lý dữ liệu vân tay khách hàng trị giá 1 tỷ, đã phân quyền và mã hóa, phạt vi phạm 20% giá "
            "trị hợp đồng.",
            "CONTRACT-PENALTY-CAP",
        ),
        (
            "Hợp đồng phát hành trái phiếu riêng lẻ cho nhà đầu tư chuyên nghiệp, đã kiểm toán, công bố kết quả sau "
            "5 ngày, trị giá 1 tỷ, phạt 30% giá trị hợp đồng.",
            "CONTRACT-PENALTY-CAP",
        ),
    ],
)
def test_every_named_scenario_is_checked(pipeline, text, rule):
    out = pipeline.run(text)
    assert out.status == "violation"
    assert rule in rules(out)


def test_two_scenarios_both_reach_the_explanation(pipeline):
    out = pipeline.run("Công ty chậm nộp thuế 10 ngày và bị lộ dữ liệu vân tay khách hàng.")
    assert "TAX-LATE-PAYMENT" in rules(out)
    assert "Quản lý thuế" in out.explanation
    assert "Bảo vệ dữ liệu cá nhân" in out.explanation


def test_a_conditional_breach_is_not_a_breach():
    facts = extract_data_protection("hợp đồng trị giá 1 tỷ, phạt 20% giá trị hợp đồng nếu lộ dữ liệu khách hàng")
    assert facts.is_breach is False


def test_partial_withholding_does_not_exempt_a_foreign_supplier(pipeline):
    out = pipeline.run("Nhà cung cấp nước ngoài không đăng ký thuế vì sàn đã khấu trừ, nộp thay một phần doanh thu.")
    assert out.status == "violation"
    assert rules(out) == {"TAXREG-FOREIGN-SUPPLIER"}


def test_withholding_without_saying_all_revenue_is_a_question(pipeline):
    out = pipeline.run("Nhà cung cấp nước ngoài không đăng ký thuế vì sàn đã khấu trừ, nộp thay.")
    assert out.status == "needs_review"
    assert "all_revenue_withheld" in {m["fact"] for m in out.missing_facts}


def test_a_foreign_company_with_full_withholding_is_in_scope(pipeline):
    out = pipeline.run(
        "Công ty nước ngoài cung cấp dịch vụ số tại Việt Nam, toàn bộ doanh thu đã được khấu trừ, nộp thay."
    )
    assert out.scenario == "vn_tax_register"
    assert out.status == "compliant"


def test_one_stop_registration_is_not_judged_on_the_ten_day_deadline(pipeline):
    out = pipeline.run(
        "Công ty thành lập ngày 1/3, được cấp giấy chứng nhận đăng ký doanh nghiệp, đăng ký thuế lần đầu sau 15 "
        "ngày làm việc."
    )
    assert "TAXREG-FIRST-DEADLINE" not in rules(out)


def test_direct_registration_is_judged_on_the_ten_day_deadline(pipeline):
    out = pipeline.run("Tổ chức được cấp quyết định thành lập, đăng ký thuế lần đầu sau 15 ngày làm việc.")
    assert rules(out) == {"TAXREG-FIRST-DEADLINE"}


def test_damages_are_not_the_penalty():
    facts = extract_contract_penalty("hợp đồng trị giá 1 tỷ, mức phạt 8% và bồi thường thiệt hại 200 triệu.")
    assert facts.penalty_vnd is None
    assert facts.penalty_percent_of_contract == 8


def test_breach_notice_in_days_before_the_verb(pipeline):
    facts = extract_data_protection("bị hack lộ dữ liệu vân tay, 5 ngày sau mới thông báo")
    assert facts.breach_notice_hours == 120


def test_a_leaked_medical_file_is_not_a_transfer_dossier():
    facts = extract_data_protection("bệnh viện bị rò rỉ hồ sơ y tế, thông báo sau 10 ngày")
    assert facts.dossier_days is None


def test_infinite_numbers_are_refused_before_the_solver():
    with pytest.raises(ValueError):
        ContractPenaltyFacts(penalty_percent_of_breached=float("inf"))


def test_a_compliant_answer_reports_facts_derived_from_percentages(pipeline):
    out = pipeline.run("Hợp đồng trị giá 1 tỷ, phạt 8% giá trị phần nghĩa vụ bị vi phạm.")
    assert out.status == "compliant"
    assert out.confidence > 0


def test_a_solver_timeout_is_not_reported_as_contradiction():
    evaluation = evaluate(
        ScenarioType.VN_CONTRACT_PENALTY, ContractPenaltyFacts(contract_value_vnd=1, penalty_vnd=1), timeout_ms=0
    )
    assert evaluation.status == "needs_review"
    assert evaluation.timed_out is True
    assert evaluation.contradictory is False
