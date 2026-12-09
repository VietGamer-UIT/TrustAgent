"""The evaluation fixtures stay usable: every golden case has hand-written gold_facts, and the unusual-phrasing set
covers the kinds of wording it is meant to, with phrases that are really in the text."""

from __future__ import annotations

import json

import pytest

from forensics.facts import FACT_MODELS, ScenarioType
from tests.conftest import REPO_ROOT

FIXTURES = REPO_ROOT / "tests" / "fixtures"
KINDS = {"stopped", "refused", "revoked", "partial", "being drafted", "planned", "negation after", "colloquial"}


def _load(name: str) -> tuple[dict, list[dict]]:
    rows = [json.loads(line) for line in (FIXTURES / name).read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows[0], rows[1:]


@pytest.mark.parametrize("name", ["golden_cases.jsonl", "unusual_phrasing.jsonl"])
def test_gold_facts_are_valid_facts_of_known_scenarios(name):
    _, cases = _load(name)
    for case in cases:
        for scenario, facts in case["gold_facts"].items():
            FACT_MODELS[ScenarioType(scenario)].model_validate(facts, strict=True)


def test_unusual_set_is_engineer_written_and_covers_every_kind():
    header, cases = _load("unusual_phrasing.jsonl")
    assert "Written by the engineer" in header["_comment"] and "NOT reviewed by a lawyer" in header["_comment"]
    assert len(cases) >= 20
    assert KINDS <= {c["kind"] for c in cases}
    assert len({c["id"] for c in cases}) == len(cases)
    phrases = {c["misleading_phrase"] for c in cases}
    assert {"mã hóa đã bị xóa", "đăng ký thuế bị bác"} <= phrases


def test_every_misleading_phrase_and_fact_is_real():
    _, cases = _load("unusual_phrasing.jsonl")
    for case in cases:
        assert case["misleading_phrase"] in case["text"], case["id"]
        for scenario, names in case["misleading_facts"].items():
            assert scenario in case["gold_facts"], case["id"]
            assert set(names) <= set(FACT_MODELS[ScenarioType(scenario)].model_fields), case["id"]
