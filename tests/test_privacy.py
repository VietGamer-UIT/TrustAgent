"""redact_pii: personal identifiers out, legal facts (amounts, days, percentages) kept."""

from __future__ import annotations

import pytest

from forensics.privacy import redact_pii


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
    ],
)
def test_legal_facts_survive(text):
    assert redact_pii(text) == text
