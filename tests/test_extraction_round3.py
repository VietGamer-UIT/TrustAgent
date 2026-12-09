"""Third batch of review repros: transfers abroad that were missed, fines read from the wrong party, figures
read from the wrong clause, and measures that were switched off. None may come back."""

from __future__ import annotations

import pytest

import forensics.semantic.parser as parser_module
from forensics.pipeline import AuditPipeline
from forensics.semantic.parser import (
    extract_bond,
    extract_contract_penalty,
    extract_data_protection,
    extract_tax_mgmt,
    extract_tax_register,
)
from tests.conftest import make_settings

DP = "ứng dụng lưu vân tay khách hàng; "


@pytest.fixture
def pipeline(tmp_path):
    return AuditPipeline(make_settings(tmp_path))


def rules(out) -> set[str]:
    return {v["rule"] for v in out.violations}


@pytest.mark.parametrize(
    "text",
    [
        "chuyển dữ liệu sang mỹ hằng ngày",
        "đồng bộ sang trung quốc mỗi đêm",
        "máy chủ ở mỹ được thuê",
        "thuê công ty hàn quốc phân tích",
        "không lưu trong nước mà chuyển sang máy chủ ở singapore",
        "vì không đủ hạ tầng trong nước nên công ty chuyển dữ liệu ra nước ngoài",
    ],
)
def test_transfers_abroad_followed_by_ordinary_words(text):
    assert extract_data_protection(DP + text).is_cross_border is True


def test_important_data_sent_to_the_us_without_an_assessment(pipeline):
    out = pipeline.run("Công ty chuyển dữ liệu quan trọng sang Mỹ hằng tuần, chưa đánh giá tác động.")
    assert out.status == "violation"
    assert "DL-IMPACT-ASSESSMENT" in rules(out)


@pytest.mark.parametrize(
    "text",
    [
        "Bên bán giao chậm nên bị phạt 12% giá trị hợp đồng, chưa gồm thuế.",
        "Phòng hành chính ký hợp đồng trị giá 1 tỷ, nếu giao chậm bên bán bị phạt 150 triệu.",
    ],
)
def test_a_contract_penalty_near_the_words_tax_or_administration(text):
    assert parser_module._contract_penalty_stated(text.lower()) is True


def test_a_tax_office_fine_is_still_not_a_contract_penalty():
    text = "công ty nộp thuế chậm theo hợp đồng dịch vụ và bị cơ quan thuế xử phạt 20 triệu."
    assert parser_module._contract_penalty_stated(text) is False


def test_a_licensed_taxpayer_may_be_registering_for_the_first_time():
    facts = extract_tax_register("nhà thầu nước ngoài đăng ký thuế sau 15 ngày làm việc.")
    assert facts.is_first_registration is None


def test_a_change_of_information_is_not_a_first_registration():
    facts = extract_tax_register("nhà thầu nước ngoài đăng ký thay đổi thông tin sau 15 ngày làm việc.")
    assert facts.is_first_registration is False


def test_a_penalty_ceiling_is_not_the_penalty():
    facts = extract_contract_penalty(
        "hợp đồng trị giá 1 tỷ, phạt vi phạm 5% giá trị hợp đồng nhưng không quá 100 triệu."
    )
    assert facts.penalty_vnd is None
    assert facts.penalty_percent_of_contract == 5


def test_an_advance_after_nhung_is_not_the_penalty():
    facts = extract_contract_penalty(
        "hợp đồng trị giá 1 tỷ, vi phạm toàn bộ hợp đồng bị phạt 50 triệu, nhưng bên mua đã tạm ứng 300 triệu."
    )
    assert facts.penalty_vnd == 50_000_000


@pytest.mark.parametrize(
    "text",
    [
        "công ty chưa vá lỗi nên bị hack",
        "công ty chưa vá lỗi bị hack",
        "công ty phải xử lý sự cố rò rỉ dữ liệu",
    ],
)
def test_breaches_after_a_negation_or_a_duty(text):
    assert extract_data_protection(DP + text).is_breach is True


@pytest.mark.parametrize(
    ("text", "fact"),
    [
        ("công ty đã tắt mã hóa", "has_security_measures"),
        ("công ty đã ngừng phân quyền truy cập", "has_access_control"),
        ("công ty đã gỡ bỏ phân quyền truy cập", "has_access_control"),
    ],
)
def test_switched_off_measures(text, fact):
    assert getattr(extract_data_protection(DP + text), fact) is False


def test_an_audit_in_progress_is_not_an_audit():
    facts = extract_bond("phát hành trái phiếu riêng lẻ, báo cáo tài chính đang được kiểm toán")
    assert facts.has_audited_financials is None


def test_a_later_retail_sale_counts_after_a_negated_one():
    facts = extract_bond(
        "phát hành trái phiếu riêng lẻ, không bán cho nhà đầu tư nhỏ lẻ; tuy vậy một phần đã bán cho người dân địa phương"
    )
    assert facts.professional_investors_only is False


def test_other_buyers_joined_with_and():
    facts = extract_bond("phát hành trái phiếu riêng lẻ cho nhà đầu tư chuyên nghiệp và người thân của giám đốc")
    assert facts.professional_investors_only is None
    assert facts.professional_or_strategic_only is None


def test_unpaid_tax_is_not_paid_on_time():
    facts = extract_tax_mgmt("công ty cam kết nộp thuế đúng hạn nhưng đến nay vẫn chưa nộp.")
    assert facts.paid_late is None
    assert facts.days_late is None


def test_not_paying_late_is_still_on_time():
    facts = extract_tax_mgmt("công ty nộp thuế đúng hạn, không nộp chậm.")
    assert facts.paid_late is False
