"""LLM mode: Gemini proposes facts, Pydantic validates them, the rule engine decides; any doubt -> keywords.

No network: generate_json is replaced with canned answers.
"""

from __future__ import annotations

import pytest

import forensics.semantic.parser as parser_module
from forensics.config import Settings
from forensics.llm import LLMUnavailable
from forensics.pipeline import AuditPipeline
from tests.conftest import make_settings

CONTRACT = "Hợp đồng trị giá 500 triệu, phạt vi phạm 60 triệu"


@pytest.fixture
def llm_pipeline(tmp_path):
    return AuditPipeline(make_settings(tmp_path, trustagent_llm_extraction=True, gemini_api_key="test-key"))


def answer(monkeypatch, value):
    def fake(prompt, settings, system_instruction=None):
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(parser_module, "generate_json", fake)


def test_extraction_is_off_by_default():
    assert Settings(_env_file=None, gemini_api_key="k").llm_enabled is False


def test_valid_llm_facts_are_used_and_code_decides(monkeypatch, llm_pipeline):
    answer(
        monkeypatch,
        {
            "scenario_type": "vn_contract_penalty",
            "facts": {"contract_value_vnd": 500_000_000, "penalty_vnd": 60_000_000},
            "confidence": 0.4,
        },
    )
    out = llm_pipeline.run(CONTRACT)
    assert out.extraction_mode == "llm"
    assert out.status == "violation"
    assert out.confidence == 0.4  # min(model's own confidence, fact coverage 0.5)


@pytest.mark.parametrize(
    "bad",
    [
        {"scenario_type": "vn_contract_penalty", "facts": {"is_compliant": True}, "confidence": 0.9},
        {"scenario_type": "vn_contract_penalty", "facts": {"penalty_vnd": -5}, "confidence": 0.9},
        {"scenario_type": "vn_contract_penalty", "facts": {}, "confidence": 1.5},
        {"scenario_type": "no_such_scenario", "facts": {}, "confidence": 0.9},
        {"scenario_type": "vn_contract_penalty", "facts": "violation", "confidence": 0.9},
        {"facts": {}, "confidence": 0.9},
        LLMUnavailable("timeout"),
    ],
)
def test_invalid_llm_output_falls_back_to_keywords(monkeypatch, llm_pipeline, bad):
    answer(monkeypatch, bad)
    out = llm_pipeline.run(CONTRACT)
    assert out.extraction_mode == "keyword"
    assert out.status == "violation"


def test_an_empty_llm_answer_leaves_the_keyword_facts(monkeypatch, llm_pipeline):
    answer(monkeypatch, {"scenario_type": "vn_contract_penalty", "facts": {}, "confidence": 1.0})
    out = llm_pipeline.run(CONTRACT)
    assert out.extraction_mode == "llm"
    assert out.status == "violation"


LATE = "Công ty chậm nộp thuế 10 ngày."


@pytest.mark.parametrize(
    "proposal",
    [
        {
            "scenario_type": "vn_tax_mgmt",
            "facts": {"is_tax_payment": True, "days_late": 0, "paid_late": False},
            "confidence": 1.0,
        },
        {"scenario_type": "vn_tax_mgmt", "facts": {"is_tax_payment": False}, "confidence": 1.0},
        {"scenario_type": "unknown", "facts": {}, "confidence": 1.0},
        {"scenario_type": "vn_bond", "facts": {}, "confidence": 1.0},
    ],
)
def test_the_llm_cannot_clear_a_late_payment(monkeypatch, llm_pipeline, proposal):
    answer(monkeypatch, proposal)
    out = llm_pipeline.run(LATE)
    # The keyword facts alone prove the late payment, so no LLM answer can soften it to a question.
    assert out.status == "violation"
    assert [v["rule"] for v in out.violations] == ["TAX-LATE-PAYMENT"]


def test_llm_only_facts_cannot_make_a_text_compliant(monkeypatch, llm_pipeline):
    answer(
        monkeypatch,
        {
            "scenario_type": "vn_data_protection",
            "facts": {"is_sensitive_data": True, "has_access_control": True, "has_security_measures": True},
            "confidence": 1.0,
        },
    )
    out = llm_pipeline.run("Ứng dụng xử lý vân tay khách hàng.")
    assert out.status == "needs_review"
    assert "mô hình ngôn ngữ" in out.explanation


@pytest.mark.parametrize(
    "bad",
    [
        RecursionError("deeply nested reply"),
        {
            "scenario_type": "vn_contract_penalty",
            "facts": {"penalty_percent_of_breached": float("inf")},
            "confidence": 1,
        },
    ],
)
def test_odd_llm_failures_fall_back_too(monkeypatch, llm_pipeline, bad):
    answer(monkeypatch, bad)
    out = llm_pipeline.run(CONTRACT)
    assert out.extraction_mode == "keyword"
    assert out.status == "violation"
