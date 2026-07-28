"""
Ollama LLM provider (future-ready).

Connects to a locally running Ollama instance. Configure in .env:
    LLM_PROVIDER=ollama
    OLLAMA_BASE_URL=http://localhost:11434
    OLLAMA_MODEL=llama3.1
"""
from __future__ import annotations
import json
import re

import httpx

from app.config import settings
from app.llm.base import LLMProvider, LLMResponse

_JSON_RE = re.compile(
    r"```(?:json)?\s*([\s\S]+?)```|(\{[\s\S]+\}|\[[\s\S]+\])", re.DOTALL
)


def _extract_json(text: str) -> dict | list | None:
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


class OllamaProvider(LLMProvider):
    """Calls a locally running Ollama instance via its HTTP REST API."""

    def __init__(self) -> None:
        self._base_url = settings.ollama_base_url.rstrip("/")
        self._model    = settings.ollama_model

    @property
    def model_name(self) -> str:
        return f"ollama/{self._model}"

    def _generate(self, prompt: str) -> str:
        url     = f"{self._base_url}/api/generate"
        payload = {"model": self._model, "prompt": prompt, "stream": False}
        with httpx.Client(timeout=180.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
        return resp.json().get("response", "")

    def complete(self, prompt: str, system_prompt: str = "") -> LLMResponse:
        parts   = [p for p in [system_prompt, prompt] if p]
        content = self._generate("\n\n".join(parts))
        return LLMResponse(content=content, parsed=None, model=self.model_name)

    def complete_json(
        self,
        prompt: str,
        system_prompt: str = "",
        expected_keys: list[str] | None = None,
    ) -> LLMResponse:
        json_hint = "Respond with valid JSON only. No prose, no markdown."
        if expected_keys:
            json_hint += f" Required top-level keys: {expected_keys}."
        parts   = [p for p in [system_prompt, json_hint, prompt] if p]
        content = self._generate("\n\n".join(parts))
        parsed  = _extract_json(content)
        return LLMResponse(content=content, parsed=parsed, model=self.model_name)
