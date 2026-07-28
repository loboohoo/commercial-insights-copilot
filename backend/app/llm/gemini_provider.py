"""
Google Gemini LLM provider.

Uses the google-generativeai SDK. Set in .env:
    LLM_PROVIDER=gemini
    GEMINI_API_KEY=your_key
    GEMINI_MODEL=gemini-1.5-flash   (or gemini-1.5-pro for higher quality)
"""
from __future__ import annotations
import json
import re
import time

import google.generativeai as genai

from app.config import settings
from app.llm.base import LLMProvider, LLMResponse

# Regex to extract JSON from model output (handles markdown fences)
_JSON_RE = re.compile(
    r"```(?:json)?\s*([\s\S]+?)```|(\{[\s\S]+\}|\[[\s\S]+\])", re.DOTALL
)


def _extract_json(text: str) -> dict | list | None:
    """Extract and parse the first JSON object/array from model output."""
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass
    m = _JSON_RE.search(text)
    if m:
        candidate = (m.group(1) or m.group(2) or "").strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
    return None


class GeminiProvider(LLMProvider):
    """Calls the Gemini API via google-generativeai SDK."""

    def __init__(self) -> None:
        if not settings.gemini_api_key:
            raise ValueError(
                "GEMINI_API_KEY is not configured. "
                "Set it in .env or use LLM_PROVIDER=mock for offline mode."
            )
        genai.configure(api_key=settings.gemini_api_key)
        self._model = genai.GenerativeModel(settings.gemini_model)

    @property
    def model_name(self) -> str:
        return settings.gemini_model

    def _call_with_retry(self, prompt: str, retries: int = 3) -> str:
        """Call the API with exponential back-off on transient errors."""
        for attempt in range(retries):
            try:
                response = self._model.generate_content(prompt)
                return response.text
            except Exception as exc:
                if attempt == retries - 1:
                    raise
                wait = 2 ** attempt
                print(f"[gemini] Retry {attempt + 1}/{retries} after error: {exc}. Waiting {wait}s.")
                time.sleep(wait)
        return ""

    def complete(self, prompt: str, system_prompt: str = "") -> LLMResponse:
        parts = [p for p in [system_prompt, prompt] if p]
        content = self._call_with_retry("\n\n".join(parts))
        return LLMResponse(content=content, parsed=None, model=self.model_name)

    def complete_json(
        self,
        prompt: str,
        system_prompt: str = "",
        expected_keys: list[str] | None = None,
    ) -> LLMResponse:
        json_instruction = (
            "IMPORTANT: Your response must be valid JSON only. "
            "Do not include any prose, explanation, or markdown fences — "
            "output only the raw JSON object."
        )
        if expected_keys:
            json_instruction += f" The JSON must contain these top-level keys: {expected_keys}."

        parts = [p for p in [system_prompt, json_instruction, prompt] if p]
        content = self._call_with_retry("\n\n".join(parts))
        parsed = _extract_json(content)

        return LLMResponse(
            content=content,
            parsed=parsed,
            model=self.model_name,
        )
