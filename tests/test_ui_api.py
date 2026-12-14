"""Endpoints the web UI relies on: the rule list, per-rule outcomes and loading history by id."""

from __future__ import annotations

import uuid

from forensics.rules.catalog import ALL_CHECKS
from tests.conftest import ACME, BETA
from tests.test_facts_api import ERASED, extract, machine_values, verify


def test_rule_list_names_every_rule_once_with_its_quote(client):
    r = client.get("/api/v1/rules", headers=ACME)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [x["id"] for x in body["rules"]] == [c.id for c in ALL_CHECKS]
    areas = {a["id"] for a in body["areas"]}
    assert {x["area"] for x in body["rules"]} <= areas
    assert all(x["quote"] and x["citation"] for x in body["rules"])
    assert all(a["keywords"] and a["name"] and a["document"] for a in body["areas"])
    thresholds = {x["id"]: x["threshold"] for x in body["rules"]}
    assert thresholds["DP-BREACH-NOTICE"] == "Tối đa 72 giờ"
    assert thresholds["CONTRACT-PENALTY-CAP"] == "Tối đa 8%"


def test_rule_list_needs_a_key(client):
    assert client.get("/api/v1/rules").status_code == 401


def test_verify_returns_every_rule_of_the_area_with_its_outcome(client):
    sheet = extract(client, ERASED)
    facts = machine_values(sheet)
    facts["vn_data_protection"]["has_security_measures"] = False
    body = verify(client, sheet, facts).json()
    checks = {c["rule"]: c for c in body["checks"]}
    dp = {c.id for c in ALL_CHECKS if c.scenario.value == "vn_data_protection"}
    assert dp <= set(checks)
    assert checks["DP-SECURITY"]["outcome"] == "violated"
    assert all(c["outcome"] in {"violated", "satisfied", "not_applicable", "undetermined"} for c in body["checks"])
    # Per-rule outcomes go back to the caller only; the stored record still reads.
    record = client.get(f"/api/v1/forensics/audit/{body['audit_id']}", headers=ACME)
    assert record.status_code == 200 and "checks" not in record.json()


def test_history_loads_only_the_ids_asked_for_and_only_the_callers_own(client):
    sheet = extract(client, ERASED)
    mine = verify(client, sheet, machine_values(sheet)).json()["audit_id"]
    other_sheet = extract(client, ERASED)
    other = verify(client, other_sheet, machine_values(other_sheet)).json()["audit_id"]

    r = client.get("/api/v1/forensics/audit", params={"ids": mine}, headers=ACME)
    assert r.status_code == 200
    assert [x["id"] for x in r.json()["items"]] == [mine] and r.json()["total"] == 1

    both = client.get("/api/v1/forensics/audit", params={"ids": f"{mine},{other}"}, headers=ACME).json()
    assert {x["id"] for x in both["items"]} == {mine, other}

    assert client.get("/api/v1/forensics/audit", params={"ids": mine}, headers=BETA).json()["items"] == []
    assert client.get("/api/v1/forensics/audit", params={"ids": ""}, headers=ACME).json()["items"] == []


def test_history_refuses_bad_or_too_many_ids(client):
    assert client.get("/api/v1/forensics/audit", params={"ids": "abc"}, headers=ACME).status_code == 422
    many = ",".join(str(uuid.uuid4()) for _ in range(101))
    assert client.get("/api/v1/forensics/audit", params={"ids": many}, headers=ACME).status_code == 422
