"""Repros from the final review: texts that came back compliant although they describe a violation or leave it
open, and identifiers that were stored unredacted. None may come back."""

from __future__ import annotations

import pytest

from forensics.pipeline import AuditPipeline
from forensics.privacy import redact_pii
from tests.conftest import make_settings

BIO = "Hệ thống lưu vân tay nhân viên, "
BOND = "Phát hành trái phiếu riêng lẻ 100 tỷ, BCTC đã kiểm toán, chỉ bán cho nhà đầu tư chuyên nghiệp"
PENALTY = "Hợp đồng trị giá 500 triệu, phạt vi phạm "


@pytest.fixture
def pipeline(tmp_path):
    return AuditPipeline(make_settings(tmp_path))


@pytest.mark.parametrize(
    "text",
    [
        # A safeguard switched off after it is named.
        BIO + "có phân quyền, mã hóa đã bị tắt.",
        BIO + "có phân quyền, mã hóa đã bị gỡ bỏ.",
        BIO + "có phân quyền, mã hóa ngừng hoạt động.",
        BIO + "phân quyền và mã hóa đều đã bị gỡ bỏ.",
        BIO + "có phân quyền và mã hóa, nhưng từ tháng 5 đã tắt cả hai.",
        BIO + "có phân quyền, đã ngưng mã hóa từ tháng trước.",
        BIO + "có phân quyền, mã hóa tạm ngưng để nâng cấp.",
        BIO + "có phân quyền, có mã hóa nhưng mã hóa đã bị vô hiệu hóa từ tháng 3.",
        # Repeating penalties, penalties far into the clause, a second penalty, a percentage in words.
        PENALTY + "0,5% giá trị phần nghĩa vụ bị vi phạm mỗi ngày, không giới hạn số ngày.",
        PENALTY + "8% giá trị phần nghĩa vụ bị vi phạm mỗi ngày chậm trễ.",
        PENALTY + "5% giá trị phần nghĩa vụ bị vi phạm cho mỗi lần vi phạm, tối đa 10 lần.",
        PENALTY + "5% giá trị phần nghĩa vụ bị vi phạm (mức này có thể điều chỉnh lên 12%).",
        PENALTY + "5% giá trị phần nghĩa vụ bị vi phạm + 50 triệu.",
        PENALTY + "5% giá trị phần nghĩa vụ bị vi phạm, phạt bổ sung bằng 20 phần trăm giá trị hợp đồng.",
        PENALTY + "30 triệu và phạt chậm giao hàng 0,5%/ngày.",
        # Buyers outside the qualified classes.
        BOND + " và bạn bè giám đốc, công bố kết quả sau 5 ngày.",
        BOND + " và các hộ gia đình, công bố kết quả sau 5 ngày.",
        BOND + ", công bố kết quả sau 5 ngày. Một phần trái phiếu bán cho người thân.",
        BOND + ", công bố kết quả sau 5 ngày. Có 3 nhà đầu tư không đủ điều kiện mua.",
        # Tax payments with an exception or a date after the deadline.
        "Công ty nộp thuế đúng hạn, ngoại trừ thuế GTGT tháng 5.",
        "Công ty nộp thuế đúng hạn. Thuế TNCN tháng 3 nộp ngày 25/4, hạn là 20/4.",
        # A refused registration, a draft or partial impact assessment.
        "Nhà cung cấp nước ngoài có doanh thu tại Việt Nam, việc đăng ký thuế đã bị từ chối.",
        "Chuyển dữ liệu quan trọng ra nước ngoài, việc đánh giá tác động mới chỉ là bản nháp.",
        "Chuyển dữ liệu quan trọng ra nước ngoài, đã đánh giá tác động cho lô dữ liệu năm 2023, các lô sau thì chưa.",
    ],
)
def test_not_compliant(pipeline, text):
    out = pipeline.run(redact_pii(text))
    assert out.status != "compliant", out.explanation


def test_a_late_payment_by_date_is_a_violation(pipeline):
    out = pipeline.run("Công ty nộp thuế đúng hạn. Thuế TNCN tháng 3 nộp ngày 25/4, hạn là 20/4.")
    assert out.status == "violation"


@pytest.mark.parametrize(
    "text",
    [
        BIO + "dữ liệu được mã hóa AES, có phân quyền truy cập.",
        BOND + ", công bố kết quả sau 5 ngày.",
        PENALTY + "5% giá trị phần nghĩa vụ bị vi phạm.",
        "Công ty nộp thuế đúng hạn.",
    ],
)
def test_plain_compliant_texts_stay_compliant(pipeline, text):
    assert pipeline.run(redact_pii(text)).status == "compliant"


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("tài khoản số 19034567890123", "19034567890123"),
        ("chuyển vào tk số 19034567890123", "19034567890123"),
        ("STK là 19034567890123", "19034567890123"),
        ("số tài khoản của khách: 1903 4567 8901 23", "1903 4567 8901 23"),
        ("tài khoản ngân hàng Techcombank 19034567890123", "19034567890123"),
        ("thẻ 4111 1111 1111 1111", "4111"),
        ("Số thẻ tín dụng 5500-0000-0000-0004", "5500"),
        ("Hộ chiếu C1234567", "C1234567"),
        ("MST cá nhân 8012345678", "8012345678"),
    ],
)
def test_account_card_and_other_identifiers_are_redacted(text, secret):
    assert secret not in redact_pii(text)


@pytest.mark.parametrize(
    "text",
    [
        "Doanh nghiệp nộp thuế GTGT mỗi quý đều đúng hạn.",
        "Doanh nghiệp nộp thuế GTGT quý 2 đúng hạn, đã trừ thuế đầu vào.",
        "Hợp đồng mua bán trị giá 1 tỷ, phạt 5% giá trị phần nghĩa vụ bị vi phạm, trừ trường hợp bất khả kháng.",
        BIO + "dữ liệu được mã hóa AES và hủy sau 2 năm, có phân quyền truy cập.",
        PENALTY + "8% giá trị phần nghĩa vụ bị vi phạm, giao hàng mỗi tháng một lần.",
        BOND + ", công bố kết quả sau 5 ngày. Mỗi trái phiếu mệnh giá 100 triệu.",
        BIO + "dữ liệu được mã hóa AES, có phân quyền truy cập. Chúng tôi tôn trọng quyền riêng tư của khách hàng.",
        # Paid five days early across the new year.
        "Doanh nghiệp nộp thuế GTGT quý 2 đúng hạn, nộp ngày 28/12, hạn là 2/1.",
    ],
)
def test_ordinary_words_do_not_cost_a_compliant_verdict(pipeline, text):
    assert pipeline.run(redact_pii(text)).status == "compliant"


@pytest.mark.parametrize(
    "text",
    [
        "Công ty nộp thuế đúng hạn. Thuế tháng 12 nộp ngày 2/1/2027, hạn là 20/12/2026.",
        "Công ty nộp thuế. Hạn nộp thuế TNCN là 20/4, công ty nộp ngày 25/4.",
        "Công ty nộp thuế TNCN nộp 25/4, hạn 20/4.",
        "Công ty nộp thuế TNCN nộp ngày 25 tháng 4, hạn là ngày 20 tháng 4.",
    ],
)
def test_late_payment_dates_in_common_forms(pipeline, text):
    assert pipeline.run(text).status == "violation"


@pytest.mark.parametrize(
    "text",
    [
        PENALTY + "0,5% giá trị phần nghĩa vụ bị vi phạm cho từng ngày chậm.",
        PENALTY + "0,5% giá trị phần nghĩa vụ bị vi phạm theo ngày.",
        PENALTY + "0,5% giá trị phần nghĩa vụ bị vi phạm, tính theo từng ngày chậm.",
    ],
)
def test_more_repeating_rates(pipeline, text):
    assert pipeline.run(text).status != "compliant"


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("số hộ chiếu là C1234567", "C1234567"),
        ("hộ chiếu Việt Nam C1234567", "C1234567"),
        ("passport no. C1234567", "C1234567"),
        ("tài khoản ngân hàng ACB của tôi là 12345678", "12345678"),
        ("số tài khoản ngân hàng Vietinbank của công ty là 12345678", "12345678"),
    ],
)
def test_identifiers_with_words_before_them(text, secret):
    assert secret not in redact_pii(text)
