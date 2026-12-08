"""redact_pii: personal identifiers out, legal facts (amounts, days, percentages) kept."""

from __future__ import annotations

import pytest

from forensics.privacy import PLACEHOLDERS, redact_pii


@pytest.mark.parametrize(
    ("raw", "secret"),
    [
        ("CCCD 079203001234 của giám đốc", "079203001234"),
        ("số CMND 123456789", "123456789"),
        ("gọi 0912345678 nhé", "0912345678"),
        ("gọi 0912 345 678 nhé", "0912 345 678"),
        ("gọi 091.234.5678 nhé", "091.234.5678"),
        ("hotline +84 912 345 678", "+84 912 345 678"),
        ("hotline 84912345678", "84912345678"),
        ("mail Nguyen.Van-A+test@cong-ty.com.vn", "Nguyen.Van-A+test@cong-ty.com.vn"),
        ("STK 0123456789012 tại VCB", "0123456789012"),
        ("số tài khoản: 1903 5555 6666 77", "1903 5555 6666 77"),
        ("tài khoản ngân hàng 9704-1234-5678", "9704-1234-5678"),
        ("TK 0123456789 tại ACB", "0123456789"),
        ("CCCD 001 099 012 345 của kế toán", "001 099 012 345"),
        ("CCCD 001.099.012.345", "001.099.012.345"),
        ("CMND 123 456 789", "123 456 789"),
        ("CMND số 012345678901", "012345678901"),
        ("gọi (+84) 912 345 678", "912 345 678"),
        ("gọi 0084912345678", "0084912345678"),
        ("gọi +84 (0) 912 345 678", "912 345 678"),
        ("tổng đài 028 3822 1234", "028 3822 1234"),
        # A following word that starts like a money unit is not a unit.
        ("CCCD 079203001234 tỉnh Bình Dương cấp", "079203001234"),
        ("gọi 0912345678 Đồng Nai", "0912345678"),
        ("SĐT 0912345678 đồng nghiệp", "0912345678"),
        ("STK 0123456789012 Đồng Tháp", "0123456789012"),
        ("CMND 123456789 Đồng Nai", "123456789"),
        ("CCCD 079203001234 tỷ lệ", "079203001234"),
        # Neighbouring digits, dashes and commas.
        ("gọi 0912345678 0987654321", "0912345678"),
        ("gọi 0912345678 0987654321", "0987654321"),
        ("gọi 0912345678-0987654321", "0912345678"),
        ("gọi 0912345678 1 lần", "0912345678"),
        ("CMND 123456789 12/05/2010", "123456789"),
        ("SĐT 0912345678,0987654321", "0912345678"),
        ("SĐT 0912345678,0987654321", "0987654321"),
        ("Người liên hệ: A,0912345678", "0912345678"),
        ("CCCD của A,079203001234", "079203001234"),
        ("hotline 84 912 345 678", "84 912 345 678"),
        ("hotline 84-912-345-678", "84-912-345-678"),
        # A leading zero means an identifier even before "đồng": no amount is written that way.
        ("Vốn 012345678901 đồng", "012345678901"),
        ("CMND 123456789 tỷ lệ", "123456789"),
        ("tổng đài (028) 3822 1234", "3822 1234"),
        ("gọi 0912–345–678", "345–678"),
        # An identifier next to an amount loses none of its digits to the amount, and vice versa.
        ("CMND 123456789 500 triệu", "123456789"),
        ("Liên hệ 0912 345 678 đồng thời gửi hợp đồng", "0912 345 678"),
        ("CCCD 001 203 004 567 đồng thời nộp", "001 203 004 567"),
        ("STK 1903 1234 5678 9012 đồng thời báo lại", "1903 1234 5678 9012"),
        ("STK 123456789 đồng thời chuyển khoản", "123456789"),
        ("liên hệ 0912 345 678 đ", "0912 345 678"),
        ("gọi 0912 345 678 tr", "0912 345 678"),
        # Long lists: every item goes, not just the first three.
        ("SĐT: 0912345678,0987654321,0901234567,0933333333", "0933333333"),
        ("CCCD 001203004567,001203004568,001203004569,001203004570", "001203004570"),
    ],
)
def test_identifiers_are_removed(raw, secret):
    out = redact_pii(raw)
    assert secret not in out
    assert "[" in out  # replaced by a visible placeholder, not silently dropped


@pytest.mark.parametrize(
    "text",
    [
        "Hợp đồng trị giá 500 triệu, phạt vi phạm 60 triệu",
        "Hợp đồng 500.000.000 đồng, phạt 8%",
        "Phát hành trái phiếu 100 tỷ, chưa kiểm toán BCTC",
        "Chậm nộp thuế 10 ngày",
        "Xử lý vân tay 500 nhân viên, nộp hồ sơ sau 80 ngày",
        "Doanh thu 1234567890 đồng",
        "Phạt vi phạm hợp đồng 5.000.000.000 đồng trên giá trị nghĩa vụ bị vi phạm 84.500.000.000 đồng",
        "Giá trị hợp đồng 84 500 000 000 đồng",
        "Chuyển vào tài khoản 100.000.000.000 đồng theo hợp đồng",
        "Số dư tài khoản 500000000 đồng",
        "Số dư tài khoản 2.500.000 VND",
        "Doanh thu 84912345678 đồng",
        "Hợp đồng trị giá 1.000.000.000,00 đồng, phạt chuyển vào tài khoản 200.000.000,00 đồng",
        "Phạt vi phạm chuyển vào TK 200.000.000,00 đồng",
        "Số dư tài khoản 120.000.000,00 đồng",
        "Chuyển vào tài khoản 500.000 tr",
        "Số dư tài khoản 1500000 million",
        "Số dư tài khoản 2000000 billion",
        "chứng minh 120.000.000,00 đồng là đủ",
        "Doanh thu 1.000.000.000.000 tại thị trường",
        # Counts are legal facts too (data-subject thresholds), even after an account keyword.
        "Chuyển dữ liệu của tài khoản 150.000 khách hàng ra nước ngoài",
        "Xử lý dữ liệu tài khoản 2.500.000 người dùng",
        "Hạch toán vào TK 131101",
    ],
)
def test_legal_facts_survive(text):
    assert redact_pii(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "Phát hành trái phiếu 100 tỷ, chưa kiểm toán BCTC. Gọi 0912345678",
        "Phát hành trái phiếu 100 tỷ, chưa kiểm toán BCTC, email a@b.vn, STK 0123456789012",
        "Hợp đồng trị giá 500 triệu, phạt 60 triệu, liên hệ 0912345678",
    ],
)
def test_redaction_does_not_change_the_detected_scenario(text):
    from forensics.semantic.parser import KeywordParser

    kp = KeywordParser()
    raw = text.replace("0912345678", "").replace("a@b.vn", "").replace("0123456789012", "")
    assert kp.detect_scenario(redact_pii(text)) == kp.detect_scenario(raw)


@pytest.mark.parametrize("placeholder", PLACEHOLDERS)
def test_placeholders_trigger_no_scenario(placeholder):
    from forensics.semantic.parser import KeywordParser
    from forensics.semantic.schemas import ScenarioType

    assert KeywordParser().detect_scenario(f"Nội dung {placeholder} khác") == ScenarioType.UNKNOWN


AMOUNT_CORPUS = [
    "Hợp đồng thương mại trị giá 1.000.000.000,00 đồng, phạt vi phạm hợp đồng chuyển vào tài khoản 200.000.000,00 đồng",
    "Hợp đồng 2 tỷ 500 triệu, phạt 300 tr, gọi 0912345678, CCCD 079203001234 tỉnh Bình Dương",
    "STK 0123456789012 Đồng Tháp nhận 50 million, TK 9704-1234-5678 nhận 1,5 tỷ",
    "Doanh thu 40,000,000 VND, SĐT 0912345678,0987654321, email a@b.vn, CMND 123456789 Đồng Nai",
    "chứng minh 120.000.000,00 đồng; hotline 84 912 345 678; tổng đài 028 3822 1234; phạt 8%",
    "CMND 123456789 500 triệu, liên hệ 0912 345 678 đồng thời gửi hợp đồng trị giá 2 tỷ",
]


@pytest.mark.parametrize("text", AMOUNT_CORPUS)
def test_redaction_never_changes_an_amount_the_rules_read(text):
    from forensics.semantic.money import find_amounts

    assert [a.vnd for a in find_amounts(redact_pii(text))] == [a.vnd for a in find_amounts(text)]


def test_redaction_does_not_flip_the_contract_verdict(tmp_path):
    from forensics.pipeline import AuditPipeline
    from tests.conftest import make_settings

    text = AMOUNT_CORPUS[0]
    pipeline = AuditPipeline(make_settings(tmp_path))
    assert pipeline.run(redact_pii(text)).is_compliant is False
    assert pipeline.run(text).is_compliant is False


def test_redaction_keeps_the_data_subject_count():
    from forensics.semantic.money import find_counts

    text = "Công ty chuyển dữ liệu cá nhân cơ bản của tài khoản 150.000 khách hàng sang máy chủ ở nước ngoài"
    assert [c.value for c in find_counts(redact_pii(text))] == [c.value for c in find_counts(text)] == [150_000]
