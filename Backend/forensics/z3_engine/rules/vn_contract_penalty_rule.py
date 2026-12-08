"""Z3 rule: contractual penalty cap under Luật Thương mại 2005, Điều 301.

Source text: legal_data/LuatThuongMai_2005_Dieu301.md
  "... nhưng không quá 8% giá trị phần nghĩa vụ hợp đồng bị vi phạm, trừ trường hợp
  quy định tại Điều 266 của Luật này."

TODO(legal-review): the parser only knows the total contract value, so the rule uses it
as the value of the breached obligation. The Điều 266 exception and the scope question
(commercial vs civil contracts) are not modelled.
"""

from __future__ import annotations

from typing import Any

from z3 import Int, Solver

from .base_rule import BusinessRule

PENALTY_CAP_PERCENT = 8


class VietnamContractPenaltyRule(BusinessRule):
    @property
    def name(self) -> str:
        return "vn_contract_penalty_ltm2005"

    @property
    def description(self) -> str:
        return "Mức phạt vi phạm hợp đồng thương mại không quá 8% giá trị nghĩa vụ bị vi phạm"

    @property
    def legal_reference(self) -> str:
        return "Điều 301 Luật Thương mại 2005"

    @property
    def legal_source_file(self) -> str:
        return "LuatThuongMai_2005_Dieu301.md"

    def encode(
        self,
        solver: Solver,
        data: dict[str, Any],
        dynamic_thresholds: dict[str, int] | None = None,
    ) -> None:
        value = Int("contract_value_vnd")
        penalty = Int("penalty_amount_vnd")
        # Without a contract value the cap cannot be checked, so the rule fails closed.
        solver.add(value > 0)
        # Integer form of penalty <= 8% * value, avoids float rounding.
        solver.add(100 * penalty <= PENALTY_CAP_PERCENT * value)
        solver.add(value == int(data.get("contract_value_vnd") or 0))
        solver.add(penalty == int(data.get("penalty_amount_vnd") or 0))

    def get_violation_detail(self, data: dict[str, Any]) -> str:
        value = int(data.get("contract_value_vnd") or 0)
        penalty = int(data.get("penalty_amount_vnd") or 0)
        cap = value * PENALTY_CAP_PERCENT // 100
        if value <= 0:
            return (
                "Căn cứ Điều 301 Luật Thương mại 2005: mức phạt tối đa tính theo giá trị phần nghĩa vụ "
                "bị vi phạm, nhưng mô tả không nêu giá trị hợp đồng nên không kiểm tra được mức trần 8%.\n"
                "  → Hướng khắc phục: bổ sung giá trị hợp đồng (hoặc phần nghĩa vụ bị vi phạm)."
            )
        return (
            "Căn cứ Điều 301 Luật Thương mại 2005: mức phạt vi phạm không quá 8% giá trị "
            f"phần nghĩa vụ hợp đồng bị vi phạm. Mức phạt {penalty:,} đồng vượt mức tối đa "
            f"{cap:,} đồng (8% của {value:,} đồng).\n"
            "  → Hướng khắc phục: điều chỉnh điều khoản phạt xuống không quá 8% giá trị "
            "phần nghĩa vụ bị vi phạm."
        ).replace(",", ".")
