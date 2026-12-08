"""Keyword parser + pipeline behaviour on concrete Vietnamese sentences."""

from __future__ import annotations

import pytest

from forensics.pipeline import AuditPipeline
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
