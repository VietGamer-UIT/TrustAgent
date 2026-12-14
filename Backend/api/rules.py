"""Rule list: the areas TrustAgent checks and every rule with its citation, as the UI shows them."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from forensics.facts import ScenarioType
from forensics.rules import catalog
from forensics.semantic.parser import KeywordParser

router = APIRouter(prefix="/api/v1", tags=["rules"])

# Short names for menus and tags; report.SCENARIO_LABELS keeps the long form with the document.
_AREAS: dict[ScenarioType, tuple[str, str, list[str]]] = {
    ScenarioType.VN_DATA_PROTECTION: (
        "Bảo vệ dữ liệu cá nhân",
        "Nghị định 356/2025/NĐ-CP",
        KeywordParser._DP_KEYWORDS + KeywordParser._SENSITIVE_KEYWORDS,
    ),
    ScenarioType.VN_DATA_LAW: (
        "Dữ liệu quan trọng, dữ liệu cốt lõi",
        "Nghị định 165/2025/NĐ-CP",
        KeywordParser._DATA_LAW_KEYWORDS,
    ),
    ScenarioType.VN_BOND: (
        "Trái phiếu doanh nghiệp riêng lẻ",
        "Nghị định 200/2026/NĐ-CP",
        KeywordParser._BOND_KEYWORDS,
    ),
    ScenarioType.VN_TAX_MGMT: ("Quản lý thuế", "Nghị định 252/2026/NĐ-CP", KeywordParser._TAX_MGMT_KEYWORDS),
    ScenarioType.VN_TAX_REGISTER: (
        "Đăng ký thuế",
        "Thông tư 90/2026/TT-BTC",
        KeywordParser._TAX_REGISTER_KEYWORDS,
    ),
    # The parser routes a contract by "hợp đồng" plus "phạt" plus a figure, not by a list.
    ScenarioType.VN_CONTRACT_PENALTY: (
        "Phạt vi phạm hợp đồng",
        "Luật Thương mại 2005",
        ["phạt vi phạm", "phạt hợp đồng", "giá trị hợp đồng", "hợp đồng"],
    ),
}

# The figure each rule checks against, written from the catalog's own constants.
_N = f"{catalog.NATSEC_BASIC_SUBJECTS:,}".replace(",", ".")
_S = f"{catalog.NATSEC_SENSITIVE_SUBJECTS:,}".replace(",", ".")
_THRESHOLDS: dict[str, str] = {
    "DP-CROSS-BORDER-DOSSIER": f"Tối đa {catalog.DOSSIER_DAYS} ngày",
    "DP-NATIONAL-SECURITY": f"Ngưỡng {_N} và {_S} người",
    "DP-BREACH-NOTICE": f"Tối đa {catalog.BREACH_NOTICE_HOURS} giờ",
    "DP-BREACH-RECORDS": f"Tối thiểu {catalog.BREACH_RECORD_YEARS} năm",
    "BOND-RESULT-DISCLOSURE": f"Tối đa {catalog.BOND_DISCLOSURE_DAYS} ngày",
    "TAXREG-FIRST-DEADLINE": f"Tối đa {catalog.TAX_REGISTRATION_WORKING_DAYS} ngày làm việc",
    "CONTRACT-PENALTY-CAP": f"Tối đa {catalog.PENALTY_CAP_PERCENT}%",
}


class Area(BaseModel):
    id: str
    name: str
    document: str
    keywords: list[str] = Field(description="Từ khoá đưa một mô tả vào lĩnh vực này")


class Rule(BaseModel):
    id: str
    area: str
    title: str
    citation: str
    quote: str = Field(description="Nguyên văn câu trong văn bản làm căn cứ")
    threshold: str = Field("", description="Ngưỡng quy tắc kiểm, nếu có")


class RuleList(BaseModel):
    areas: list[Area]
    rules: list[Rule]


def _keywords(words: list[str]) -> list[str]:
    return list(dict.fromkeys(w.lower() for w in words))


@router.get("/rules", response_model=RuleList, summary="Các lĩnh vực và quy định đang kiểm")
async def list_rules() -> RuleList:
    return RuleList(
        areas=[
            Area(id=s.value, name=name, document=doc, keywords=_keywords(words))
            for s, (name, doc, words) in _AREAS.items()
        ],
        rules=[
            Rule(
                id=c.id,
                area=c.scenario.value,
                title=c.title,
                citation=c.citation,
                quote=c.quote,
                threshold=_THRESHOLDS.get(c.id, ""),
            )
            for c in catalog.ALL_CHECKS
        ],
    )
