"""Keyword parser + pipeline behaviour on concrete Vietnamese sentences."""

from __future__ import annotations

import pytest

from forensics.pipeline import AuditPipeline
from forensics.semantic.money import find_amounts
from forensics.semantic.parser import KeywordParser, explain_result
from forensics.semantic.schemas import ScenarioType
from tests.conftest import make_settings

KP = KeywordParser()


@pytest.fixture
def pipeline(tmp_path):
    return AuditPipeline(make_settings(tmp_path))


@pytest.mark.parametrize(
    ("text", "scenario"),
    [
        (
            "Theo hợp đồng lao động, hệ thống xử lý vân tay 500 nhân viên, chưa mã hóa, có nguy cơ bị phạt",
            ScenarioType.VN_DATA_PROTECTION,
        ),
        (
            "Phát hành trái phiếu 100 tỷ theo hợp đồng bảo lãnh, chưa kiểm toán BCTC, điều khoản phạt 1%",
            ScenarioType.VN_BOND,
        ),
        ("Hợp đồng mua bán trị giá 500 triệu, phạt vi phạm 60 triệu", ScenarioType.VN_CONTRACT_PENALTY),
    ],
)
def test_contract_wording_does_not_hide_other_scenarios(text, scenario):
    assert KP.detect_scenario(text) == scenario


@pytest.mark.parametrize(
    "text",
    [
        "Hợp đồng mua bán trị giá 500 triệu, phạt vi phạm 60 triệu",
        "Phạt vi phạm 60 triệu theo hợp đồng trị giá 500 triệu",
        "Hợp đồng 500.000.000 đồng, phạt 10% giá trị hợp đồng",
    ],
)
def test_penalty_above_8_percent_is_a_violation(pipeline, text):
    out = pipeline.run(text)
    assert out.scenario == "vn_contract_penalty"
    assert out.z3_status == "UNSAT"
    assert "Điều 301" in out.explanation


def test_penalty_within_cap_is_compliant(pipeline):
    out = pipeline.run("Hợp đồng mua bán trị giá 500 triệu, phạt vi phạm 40 triệu")
    assert out.z3_status == "SAT" and out.is_compliant


def test_missing_contract_value_is_never_compliant(pipeline):
    out = pipeline.run("Hợp đồng có điều khoản phạt 60 triệu đồng")
    assert not out.is_compliant


def test_unknown_status_is_not_reported_as_violation():
    text = explain_result("Hợp đồng x", "UNKNOWN", [], scenario="vn_contract_penalty")
    assert "VI PHẠM" not in text and "CHẶN" not in text


@pytest.mark.parametrize(
    "text",
    [
        "Hợp đồng trị giá " + "9" * 400 + " tỷ, phạt 1 triệu",
        "Phát hành trái phiếu 1.000.000 tỷ, chưa kiểm toán BCTC",
        "Hợp đồng trị giá 1" + ".000" * 300 + " tỷ, phạt 1 triệu",
        "phạt 1e999 đồng theo hợp đồng",
    ],
)
def test_absurd_numbers_do_not_crash(pipeline, text):
    pipeline.run(text)


def test_bond_amount_uses_thousands_separator():
    assert KP.parse_vn_bond("Phát hành trái phiếu 1.000 tỷ").issuance_amount_billion_vnd == 1000
    assert KP.parse_vn_bond("Phát hành trái phiếu 500 triệu").issuance_amount_billion_vnd == 0.5


@pytest.mark.parametrize(
    "text",
    [
        "Hợp đồng cung cấp dịch vụ cho khách hàng trị giá 500 triệu, phạt vi phạm 100 triệu.",
        "Hợp đồng thuê nhân viên trị giá 500 triệu, phạt vi phạm 100 triệu.",
        "Hợp đồng cung cấp thiết bị y tế trị giá 500 triệu, phạt vi phạm 100 triệu.",
        "Hợp đồng trị giá 500 triệu, thanh toán theo hóa đơn điện tử, phạt vi phạm 100 triệu",
        "Hợp đồng trị giá 500 triệu, có bảo lãnh thanh toán của ngân hàng, phạt vi phạm 100 triệu",
        "Hợp đồng trị giá 500 triệu, phạt 1000%.",
        "Hợp đồng trị giá 500 triệu, phạt 10000000000000000 đồng.",
        "Hợp đồng trị giá 500 triệu, phạt " + "9" * 60 + " đồng.",
    ],
)
def test_contract_penalties_over_the_cap_are_caught(pipeline, text):
    out = pipeline.run(text)
    assert out.scenario == "vn_contract_penalty"
    assert out.z3_status == "UNSAT"


@pytest.mark.parametrize(
    "text",
    [
        "Hợp đồng phạt 5% giá trị hợp đồng 500 triệu.",
        "Hợp đồng phạt 5% trên tổng giá trị 500 triệu.",
        "Hợp đồng không phạt vi phạm, trị giá 500 triệu.",
        "Hợp đồng trị giá 2 tỷ 500 triệu, phạt 190 triệu",
        "Hợp đồng trị giá 500.000.000đ, phạt 30 tr",
    ],
)
def test_contract_penalties_within_the_cap_pass(pipeline, text):
    out = pipeline.run(text)
    assert out.scenario == "vn_contract_penalty"
    assert out.z3_status == "SAT", out.violations


@pytest.mark.parametrize(
    ("raw", "vnd"),
    [
        ("100 tỷ", 100 * 10**9),
        ("1,5 tỷ", 1_500_000_000),
        ("1.5 tỷ", 1_500_000_000),
        ("2,000 tỷ", 2000 * 10**9),
        ("1.500 tỷ", 1500 * 10**9),
        ("40,000,000 VND", 40_000_000),
        ("100.000.000.000 đồng", 100 * 10**9),
        ("500.000.000đ", 500_000_000),
        ("30 tr", 30_000_000),
        ("2 tỷ 500 triệu", 2_500_000_000),
        ("50 million", 50_000_000),
    ],
)
def test_money_amounts(raw, vnd):
    assert [a.vnd for a in find_amounts(raw)] == [vnd]


def test_tax_amounts_use_the_shared_money_parser():
    assert KP.parse_vn_tax_mgmt("Doanh nghiệp hoàn thuế 1,5 tỷ").refund_amount_million_vnd == 1500
    assert KP.parse_vn_tax_mgmt("Công ty nợ thuế 2.000.000.000 đồng").tax_debt_million_vnd == 2000
