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
        "Vốn 012345678901 đồng",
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
