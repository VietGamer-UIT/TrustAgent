import operator
from typing import Annotated, Any, TypedDict


class TrustAgentState(TypedDict):
    incident_id: str
    evidence_paths: list[str]
    extracted_data: dict[str, Any]
    hoa_don_list: list[dict[str, Any]]
    ket_qua_mst: list[dict[str, Any]]
    tax_warnings: list[dict[str, Any]]
    z3_status: str
    legal_violations: list[dict[str, Any]]
    current_agent: str
    messages: Annotated[list[dict[str, Any]], operator.add]
    error_log: Annotated[list[dict[str, Any]], operator.add]
    final_audit_log: dict[str, Any]
