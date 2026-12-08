"""Vietnamese explanation built from a fixed template. The LLM never writes it."""

from __future__ import annotations

from dataclasses import dataclass, field

from forensics.facts import ScenarioType, fact_question
from forensics.rules.engine import Evaluation, Outcome, Status

DISCLAIMER = (
    "Lưu ý: đây là kết quả hỗ trợ ra quyết định, được tạo tự động từ mô tả bạn nhập và các văn bản pháp luật "
    "lưu trong hệ thống, không phải ý kiến pháp lý. Hãy nhờ kế toán hoặc luật sư xác nhận trước khi hành động."
)

SCENARIO_LABELS: dict[ScenarioType, str] = {
    ScenarioType.VN_DATA_PROTECTION: "Bảo vệ dữ liệu cá nhân (Nghị định 356/2025/NĐ-CP)",
    ScenarioType.VN_DATA_LAW: "Dữ liệu quan trọng, dữ liệu cốt lõi (Nghị định 165/2025/NĐ-CP)",
    ScenarioType.VN_BOND: "Trái phiếu doanh nghiệp riêng lẻ (Nghị định 200/2026/NĐ-CP)",
    ScenarioType.VN_TAX_MGMT: "Quản lý thuế (Nghị định 252/2026/NĐ-CP)",
    ScenarioType.VN_TAX_REGISTER: "Đăng ký thuế (Thông tư 90/2026/TT-BTC, Nghị định 252/2026/NĐ-CP)",
    ScenarioType.VN_CONTRACT_PENALTY: "Phạt vi phạm hợp đồng (Điều 301 Luật Thương mại 2005)",
}

STATUS_LABELS: dict[Status, str] = {
    Status.VIOLATION: "VI PHẠM",
    Status.COMPLIANT: "TUÂN THỦ các quy tắc đã kiểm tra",
    Status.NEEDS_REVIEW: "CẦN XEM XÉT THÊM",
    Status.OUT_OF_SCOPE: "NGOÀI PHẠM VI",
}


@dataclass(frozen=True)
class Section:
    """One scenario's result as the explanation shows it."""

    evaluation: Evaluation
    facts: dict = field(default_factory=dict)
    # An LLM-proposed fact would have made this compliant, but the text alone does not say so.
    unconfirmed: bool = False
    # A word in the text that may be an exception or a reversal the parser did not read ("ngoại trừ", "đã tắt").
    doubt: str = ""


def explain(sections: list[Section], status: Status) -> str:
    """The whole explanation: one block per scenario, the overall verdict first, the disclaimer last."""
    if status == Status.OUT_OF_SCOPE:
        areas = "; ".join(SCENARIO_LABELS.values())
        return "\n".join(
            [
                f"Kết luận: {STATUS_LABELS[Status.OUT_OF_SCOPE]}.",
                f"Mô tả không thuộc lĩnh vực TrustAgent đang hỗ trợ: {areas}.",
                "",
                DISCLAIMER,
            ]
        )
    if len(sections) == 1:
        lines = _section(sections[0])
    else:
        lines = [
            f"Kết luận chung: {STATUS_LABELS[status]}.",
            f"Mô tả liên quan đến {len(sections)} lĩnh vực; kết luận chung lấy kết quả nặng nhất.",
        ]
        for section in sections:
            lines += ["", *_section(section)]
    return "\n".join([*lines, "", DISCLAIMER])


def _section(section: Section) -> list[str]:
    evaluation, facts = section.evaluation, section.facts
    lines = [
        f"Lĩnh vực: {SCENARIO_LABELS[evaluation.scenario]}",
        f"Kết luận: {STATUS_LABELS[evaluation.status]}.",
    ]
    if evaluation.timed_out:
        lines += ["", "Bộ giải logic hết thời gian trước khi kết luận được. Hãy rút gọn mô tả và thử lại."]
    elif evaluation.contradictory:
        lines += ["", "Các dữ kiện trích được từ mô tả mâu thuẫn nhau, nên không thể kết luận. Hãy viết lại rõ hơn."]
    if section.unconfirmed:
        lines += [
            "",
            "Một số dữ kiện chỉ do mô hình ngôn ngữ đề xuất, mô tả không nói rõ, nên chưa thể kết luận tuân thủ.",
        ]
    if section.doubt:
        lines += [
            "",
            f"Mô tả có cụm “{section.doubt}”, có thể là một ngoại lệ hoặc một biện pháp đã ngừng mà hệ thống chưa "
            "đọc chắc được, nên chưa thể kết luận tuân thủ. Hãy kiểm tra lại đoạn đó.",
        ]

    violated = evaluation.violations
    if violated:
        lines += ["", "Vi phạm:"]
        for i, r in enumerate(violated, 1):
            lines.append(f"{i}. {r.check.violation(facts)} Căn cứ: {r.check.citation}.")

    if evaluation.missing_facts:
        lines += ["", "Cần bổ sung thông tin để kết luận:"]
        lines += [f"- {fact_question(evaluation.scenario, f)}" for f in evaluation.missing_facts]

    applied = [r for r in evaluation.results if r.outcome == Outcome.SATISFIED]
    if applied:
        lines += ["", "Đáp ứng:"]
        lines += [f"- {r.check.title} ({r.check.citation})." for r in applied]

    if not evaluation.contradictory and not violated and not applied and not evaluation.missing_facts:
        lines += ["", "Mô tả không nêu hoạt động nào mà các quy tắc của lĩnh vực này áp dụng."]
    return lines
