"""Single Gemini adapter (google-genai SDK). The LLM proposes facts; it never decides compliance."""

from __future__ import annotations

import json
import re
from typing import Any

from forensics.config import Settings


class LLMUnavailable(RuntimeError):
    """Raised when the LLM is disabled, unreachable, or returns unusable output."""


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise LLMUnavailable("LLM did not return valid JSON") from exc
    if not isinstance(data, dict):
        raise LLMUnavailable("LLM JSON is not an object")
    return data


def generate_json(prompt: str, settings: Settings, system_instruction: str | None = None) -> dict[str, Any]:
    """Call Gemini once and parse a JSON object. Raises LLMUnavailable on any failure."""
    if not settings.llm_enabled:
        raise LLMUnavailable("LLM extraction is disabled")
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=int(settings.llm_timeout_s * 1000)),
        )
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                system_instruction=system_instruction,
            ),
        )
    except Exception as exc:  # network, auth, quota, SDK errors: caller falls back to keywords
        raise LLMUnavailable(type(exc).__name__) from exc
    return _extract_json(response.text or "")


def generate_text(prompt: str, settings: Settings) -> str:
    """Free-text generation (legacy legal lookup). Raises LLMUnavailable on any failure.

    Same switch as extraction: text only leaves the server when TRUSTAGENT_LLM_EXTRACTION is on.
    """
    if not settings.llm_enabled:
        raise LLMUnavailable("LLM is disabled")
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=int(settings.llm_timeout_s * 1000)),
        )
        response = client.models.generate_content(model=settings.gemini_model, contents=prompt)
    except Exception as exc:
        raise LLMUnavailable(type(exc).__name__) from exc
    text = (response.text or "").strip()
    if not text:
        raise LLMUnavailable("Empty LLM answer")
    return text
