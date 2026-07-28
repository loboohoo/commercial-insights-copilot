"""
LLM provider factory.

Returns the configured provider based on LLM_PROVIDER env var.
Falls back to MockProvider with a warning if the primary provider fails
(e.g. missing API key).
"""
from __future__ import annotations
from app.config import settings
from app.llm.base import LLMProvider


def get_provider() -> LLMProvider:
    """
    Instantiate and return the configured LLM provider.

    Priority:
        1. LLM_PROVIDER env var (gemini | ollama | mock)
        2. Auto-fallback to MockProvider on initialisation failure
    """
    provider_name = settings.llm_provider.lower()

    if provider_name == "gemini":
        try:
            from app.llm.gemini_provider import GeminiProvider
            return GeminiProvider()
        except Exception as exc:
            print(f"[llm.factory] GeminiProvider failed ({exc}). Falling back to MockProvider.")

    if provider_name == "ollama":
        try:
            from app.llm.ollama_provider import OllamaProvider
            return OllamaProvider()
        except Exception as exc:
            print(f"[llm.factory] OllamaProvider failed ({exc}). Falling back to MockProvider.")

    from app.llm.mock_provider import MockProvider
    return MockProvider()
