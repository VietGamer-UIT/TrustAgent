"""Second batch of review repros: readings that were too eager or too narrow. None may come back."""

from __future__ import annotations

import pytest

import forensics.semantic.parser as parser_module
from forensics.pipeline import AuditPipeline
from forensics.semantic.parser import (
    extract_bond,
    extract_data_protection,
    extract_tax_mgmt,
    extract_tax_register,
)
from tests.conftest import make_settings


@pytest.fixture
def pipeline(tmp_path):
    return AuditPipeline(make_settings(tmp_path))


def rules(out) -> set[str]:
    return {v["rule"] for v in out.violations}


def test_a_larger_penalty_after_nhung_still_counts(pipeline):
    out = pipeline.run(
        "Hợp đồng trị giá 1 tỷ. Nếu vi phạm toàn bộ hợp đồng, bên vi phạm bị phạt 50 triệu, nhưng trường hợp tái "
        "phạm là 150 triệu."
    )
    assert out.status == "violation"


@pytest.mark.parametrize(
    "text",
    [
        "Nhà thầu nước ngoài thay đổi thông tin đăng ký thuế sau 15 ngày làm việc.",
        "Công ty TNHH Xây dựng ABC là nhà thầu thi công trong nước, đăng ký thuế lần đầu sau 12 ngày làm việc.",
        "Công ty cổ phần mới thành lập, được cấp giấy phép xây dựng nhà xưởng, đăng ký thuế lần đầu sau 12 ngày "
        "làm việc.",
    ],
)
def test_the_ten_day_deadline_needs_a_direct_first_registration(pipeline, text):
    assert "TAXREG-FIRST-DEADLINE" not in rules(pipeline.run(text))


def test_a_foreign_contractor_registering_for_the_first_time(pipeline):
    out = pipeline.run("Nhà thầu nước ngoài đăng ký thuế lần đầu sau 15 ngày làm việc kể từ ngày ký hợp đồng.")
    assert "TAXREG-FIRST-DEADLINE" in rules(out)


@pytest.mark.parametrize(
    "text",
    [
        "công ty mỹ phẩm thu thập vân tay của 20.000 nhân viên",
        "máy chủ đặt tại mỹ đình lưu vân tay khách hàng",
        "chi nhánh tại lào cai lưu vân tay khách hàng",
        "gửi dữ liệu vân tay cho nga ở phòng nhân sự",
        "công ty không gửi dữ liệu vân tay cho đối tác trung quốc",
        "nếu cần sẽ chuyển dữ liệu vân tay sang singapore",
    ],
)
def test_words_that_only_look_like_a_transfer_abroad(text):
    assert extract_data_protection(text).is_cross_border is False


@pytest.mark.parametrize(
    "text",
    [
        "máy chủ lưu vân tay đặt ở nhật",
        "dữ liệu vân tay được sao lưu tại pháp",
        "đối tác tại đức xử lý dữ liệu vân tay",
        "trước đây công ty không chuyển dữ liệu ra nước ngoài; từ tháng 3 đã chuyển dữ liệu ra nước ngoài",
        "không chuyển dữ liệu ra nước ngoài, máy chủ đặt ở singapore",
    ],
)
def test_transfers_abroad_that_were_missed(text):
    assert extract_data_protection(text).is_cross_border is True


def test_a_domestic_cosmetics_firm_is_not_judged_as_a_transfer(pipeline):
    out = pipeline.run(
        "Công ty mỹ phẩm thu thập vân tay của 20.000 nhân viên, có phân quyền truy cập và mã hóa dữ liệu, chưa "
        "đánh giá tác động đến an ninh quốc gia."
    )
    assert "DP-NATIONAL-SECURITY" not in rules(out)


def test_one_negated_offering_does_not_hide_the_private_one():
    facts = extract_bond("công ty không chào bán trái phiếu ra công chúng mà chào bán trái phiếu riêng lẻ")
    assert facts.is_private_offering is True


@pytest.mark.parametrize(
    ("text", "fact"),
    [
        ("phân quyền truy cập: chưa xây dựng", "has_access_control"),
        ("phân quyền truy cập còn thiếu", "has_access_control"),
        ("phân quyền truy cập thì chưa có", "has_access_control"),
        ("phân quyền truy cập hiện chưa có", "has_access_control"),
        ("mã hóa chưa hoàn thiện", "has_security_measures"),
        ("mã hóa không hề có", "has_security_measures"),
        ("phân quyền truy cập chưa từng được thiết lập", "has_access_control"),
        ("có mã hóa và phân quyền truy cập đều chưa", "has_access_control"),
        ("về phân quyền truy cập, công ty chưa làm", "has_access_control"),
    ],
)
def test_negations_after_the_keyword(text, fact):
    facts = extract_data_protection(f"ứng dụng xử lý vân tay khách hàng; {text}")
    assert getattr(facts, fact) is False


@pytest.mark.parametrize(
    ("text", "fact", "value"),
    [
        ("đã ban hành quy định phân quyền truy cập và mã hóa dữ liệu", "has_access_control", True),
        ("có mã hóa không?", "has_security_measures", None),
    ],
)
def test_readings_that_are_not_negations(text, fact, value):
    assert getattr(extract_data_protection(f"ứng dụng xử lý vân tay; {text}"), fact) is value


def test_a_restriction_on_staff_is_access_control(pipeline):
    out = pipeline.run(
        "Ứng dụng xử lý vân tay khách hàng, chỉ admin được phân quyền, nhân viên khác không có quyền truy cập, dữ "
        "liệu được mã hóa."
    )
    assert "DP-ACCESS" not in rules(out)


def test_an_llm_disagreement_does_not_hide_a_keyword_violation(monkeypatch, tmp_path):
    monkeypatch.setattr(
        parser_module,
        "generate_json",
        lambda prompt, settings, system_instruction=None: {
            "scenario_type": "vn_contract_penalty",
            "facts": {"penalty_vnd": 10_000_000, "penalty_percent_of_breached": 5},
            "confidence": 1.0,
        },
    )
    llm = AuditPipeline(make_settings(tmp_path, trustagent_llm_extraction=True, gemini_api_key="test-key"))
    out = llm.run("Hợp đồng trị giá 500 triệu, phạt vi phạm 60 triệu.")
    assert out.status == "violation"
    assert "mô hình ngôn ngữ" not in out.explanation


def test_digital_transformation_is_not_a_convertible_bond(pipeline):
    text = (
        "Công ty chào bán trái phiếu riêng lẻ để tài trợ dự án chuyển đổi số, bán cho nhà đầu tư chiến lược, báo "
        "cáo tài chính đã kiểm toán, công bố kết quả sau 5 ngày."
    )
    assert extract_bond(text.lower()).is_convertible_or_warrant is False
    assert pipeline.run(text).status != "compliant"


def test_a_mention_of_strategic_investors_is_not_only_strategic_investors(pipeline):
    text = (
        "Công ty phát hành trái phiếu chuyển đổi riêng lẻ cho nhà đầu tư chiến lược và người lao động, đã kiểm "
        "toán, công bố kết quả sau 5 ngày."
    )
    assert extract_bond(text.lower()).professional_or_strategic_only is None
    assert pipeline.run(text).status != "compliant"


def test_individual_professional_investors_are_not_retail(pipeline):
    out = pipeline.run(
        "Công ty đại chúng chào bán trái phiếu chuyển đổi riêng lẻ cho nhà đầu tư cá nhân chuyên nghiệp."
    )
    assert "BOND-CONVERTIBLE-INVESTORS" not in rules(out)


def test_a_tax_fine_is_not_a_contract_penalty(pipeline):
    out = pipeline.run(
        "Công ty ký hợp đồng thuê văn phòng trị giá 100 triệu. Năm 2025 công ty nộp thuế GTGT chậm 5 ngày và bị "
        "phạt 20 triệu đồng."
    )
    assert rules(out) == {"TAX-LATE-PAYMENT"}


def test_the_scenario_field_names_the_area_that_set_the_status(pipeline):
    out = pipeline.run(
        "Công ty nộp thuế TNDN đúng hạn. Công ty có hợp đồng tư vấn trị giá 100 triệu, phạt vi phạm 20 triệu đồng."
    )
    assert out.status == "violation"
    assert out.scenario == "vn_contract_penalty"


def test_a_price_excluding_vat_is_not_a_tax_payment():
    facts = extract_tax_mgmt("hợp đồng giá 100 triệu (chưa gồm thuế gtgt), bên mua nộp tiền trong 10 ngày, phạt 5%")
    assert facts.is_tax_payment is False


def test_on_time_payment_wording():
    assert extract_tax_mgmt("công ty nộp thuế tncn cho nhân viên đúng hạn").days_late == 0
    assert extract_tax_mgmt("công ty nộp tờ khai thuế đúng hạn").days_late is None


@pytest.mark.parametrize(
    "text",
    [
        "nhà cung cấp nước ngoài chưa đăng ký thuế vì ngân hàng khấu trừ, nộp thay thuế. toàn bộ hợp đồng ký bằng "
        "tiếng anh.",
        "nhà cung cấp nước ngoài chưa đăng ký thuế, toàn bộ doanh thu từ quảng cáo đã được khấu trừ, nộp thay",
        "nhà cung cấp nước ngoài chưa đăng ký thuế, toàn bộ doanh thu được khấu trừ, nộp thay, trừ doanh thu bán "
        "ứng dụng",
    ],
)
def test_full_withholding_needs_all_revenue(text):
    assert extract_tax_register(text).all_revenue_withheld is not True


def test_one_solver_budget_per_request(tmp_path):
    out = AuditPipeline(make_settings(tmp_path, z3_timeout_ms=0)).run(
        "Hợp đồng trị giá 1 tỷ, phạt 8% giá trị phần nghĩa vụ bị vi phạm."
    )
    assert out.status == "needs_review"
    assert "hết thời gian" in out.explanation
