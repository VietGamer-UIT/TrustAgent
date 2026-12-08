"""Legal text access over `legal_data/` (in-memory, no vector DB)."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from forensics.config import LEGAL_DATA_DIR

logger = logging.getLogger(__name__)

SCENARIO_TO_FILE: dict[str, str] = {
    "vn_data_protection": "NghiDinh_356_2025_PDPD.md",
    "vn_data_law": "NghiDinh_165_2025.md",
    "vn_bond": "NghiDinh_200_2026.md",
    "vn_tax_mgmt": "NghiDinh_252_2026.md",
    "vn_tax_register": "ThongTu_90_2026_DangKyThue.md",
    "vn_contract_penalty": "LuatThuongMai_2005_Dieu301.md",
}

_TOKEN = re.compile(r"[\wÀ-ỹ]{2,}")
_STOP = set(
    "là bao lâu gì nào cần có theo thế như của và hoặc để với trong tại về các một được không khi cho sẽ đã đang này đó".split()
)


class LegalRetriever:
    def __init__(self, data_dir: Path | None = None) -> None:
        self._data_dir = data_dir or LEGAL_DATA_DIR
        self._docs: dict[str, str] = {}
        for scenario, filename in SCENARIO_TO_FILE.items():
            path = self._data_dir / filename
            if path.exists():
                self._docs[scenario] = path.read_text(encoding="utf-8-sig")
            else:
                logger.warning("Legal document missing: %s", filename)
        self._paragraphs = [
            (SCENARIO_TO_FILE[s], p.strip())
            for s, doc in self._docs.items()
            for p in doc.split("\n\n")
            if len(p.strip()) > 40
        ]

    def get_legal_text(self, scenario_type: str) -> str:
        return self._docs.get(scenario_type, "")

    def search(self, query: str, k: int = 4) -> list[tuple[str, str]]:
        """Keyword search over paragraphs. Returns [(source_file, paragraph)] best first."""
        tokens = {t.lower() for t in _TOKEN.findall(query)} - _STOP
        if not tokens:
            return []
        scored = []
        for source, para in self._paragraphs:
            low = para.lower()
            hits = sum(1 for t in tokens if t in low)
            if hits:
                scored.append((hits * 100 + sum(low.count(t) for t in tokens), source, para))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [(source, para) for _, source, para in scored[:k]]
