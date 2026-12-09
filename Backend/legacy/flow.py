"""Legacy invoice flow: XML invoice checks (document agent) -> tax/MST checks (tax agent)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from legacy.document_agent import chung_tu_agent_node
from legacy.state import TrustAgentState
from legacy.tax_compliance_agent import tuan_thu_agent_node


async def run_document_flow(incident_id: str, evidence_paths: list[str]) -> dict[str, Any]:
    state: TrustAgentState = {
        "incident_id": incident_id,
        "evidence_paths": evidence_paths,
        "extracted_data": {},
        "hoa_don_list": [],
        "ket_qua_mst": [],
        "tax_warnings": [],
        "z3_status": "UNKNOWN",
        "legal_violations": [],
        "current_agent": "document_agent",
        "messages": [],
        "error_log": [],
        "final_audit_log": {},
    }
    state.update(await chung_tu_agent_node(state))
    if state["hoa_don_list"]:
        state.update(await tuan_thu_agent_node(state))
    return _summarize(incident_id, state)


def _summarize(incident_id: str, state: TrustAgentState) -> dict[str, Any]:
    canh_bao = [
        {
            "loai": w.get("loai_loi", "Thuế"),
            "so_hoa_don": w.get("so_hoa_don") or "N/A",
            "mo_ta": w.get("mo_ta") or w.get("chi_tiet") or "",
            "muc_do": w.get("muc_do", "cao"),
            "nguon": "Kiểm tra chứng từ",
        }
        for w in state.get("tax_warnings", [])
    ]
    finished = datetime.now(UTC).isoformat()
    risk = "nghiêm trọng" if canh_bao else "thấp"
    summary = "Phát hiện sai sót trên chứng từ." if canh_bao else "Không phát hiện sai sót trên chứng từ."
    report = {
        "ma_phien": incident_id,
        "trang_thai": "Hoàn tất",
        "muc_do_rui_ro": risk,
        "tom_tat": summary,
        "danh_sach_canh_bao": canh_bao,
        "ket_qua_mst": state.get("ket_qua_mst", []),
        "khuyen_nghi": ["Rà soát các cảnh báo với kế toán"] if canh_bao else ["Lưu trữ hồ sơ bình thường"],
        "agents_da_chay": ["document_agent", "tax_compliance_agent"],
        "so_loi": len(state.get("error_log", [])),
        "so_vong_lap": 1,
        "hoan_tat_luc": finished,
    }
    return {
        "graph_run_id": f"legacy-{incident_id}",
        "ma_phien": incident_id,
        "trang_thai": "Hoàn tất",
        "muc_do_rui_ro": risk,
        "tom_tat": summary,
        "so_vong_lap": 1,
        "hoan_tat_luc": finished,
        "bao_cao_kiem_tra": report,
    }
