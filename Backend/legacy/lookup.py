"""Legal lookup (legacy): keyword search over legal_data, optional Gemini summary."""

from __future__ import annotations

import logging
from functools import lru_cache

from forensics.config import Settings
from forensics.llm import LLMUnavailable, generate_text
from forensics.rag.retriever import LegalRetriever

logger = logging.getLogger(__name__)

NO_MATCH = "Chưa tìm thấy đoạn luật khớp trực tiếp trong kho văn bản hiện có."
DISCLAIMER = "Lưu ý: đây là trích dẫn tự động từ văn bản pháp luật, không thay thế tư vấn pháp lý."


@lru_cache(maxsize=1)
def _retriever() -> LegalRetriever:
    return LegalRetriever()


def answer_legal_question(query: str, settings: Settings) -> tuple[str, str]:
    query = (query or "").strip()
    if not query:
        return "Vui lòng nhập câu hỏi pháp lý.", ""
    hits = _retriever().search(query, k=4)
    if not hits:
        return NO_MATCH, ""
    context = "\n\n".join(f"### Nguồn: {source}\n\n{para}" for source, para in hits)
    try:
        prompt = (
            "Bạn là trợ lý tra cứu pháp luật Việt Nam. Chỉ dựa vào NGỮ CẢNH để trả lời ngắn gọn "
            "(tối đa 6 câu), nêu rõ văn bản và điều khoản. Nếu ngữ cảnh không đủ, nói rõ.\n\n"
            f"NGỮ CẢNH:\n{context[:6000]}\n\nCÂU HỎI: {query}"
        )
        answer = generate_text(prompt, settings)
    except LLMUnavailable as exc:
        logger.info("Legal lookup without LLM (%s)", type(exc).__name__)
        answer = "\n\n".join(para for _, para in hits[:2])
    return f"{answer}\n\n{DISCLAIMER}", context
