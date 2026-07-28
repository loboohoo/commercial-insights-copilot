"""
Abstract LLM provider interface.

All agent code calls provider methods through this interface, making it
trivial to swap between Gemini, Ollama, or the offline MockProvider.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class LLMResponse:
    """Normalised response from any LLM provider."""
    content: str             # Raw text content
    parsed: dict | None      # Pre-parsed JSON (if structured call)
    model: str               # Model name that generated this
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LLMProvider(ABC):
    """
    Abstract base class for LLM providers.

    Concrete implementations: GeminiProvider, OllamaProvider, MockProvider.
    Swap providers via the LLM_PROVIDER environment variable.
    """

    @abstractmethod
    def complete(self, prompt: str, system_prompt: str = "") -> LLMResponse:
        """
        Free-form text completion.

        Args:
            prompt: The user-turn prompt.
            system_prompt: Optional system instruction prepended to the call.

        Returns:
            LLMResponse with `content` populated.
        """

    @abstractmethod
    def complete_json(
        self,
        prompt: str,
        system_prompt: str = "",
        expected_keys: list[str] | None = None,
    ) -> LLMResponse:
        """
        Request a structured JSON response.

        The provider instructs the model to respond with valid JSON only.
        `LLMResponse.parsed` will contain the parsed dict on success.

        Args:
            prompt: Prompt describing the JSON schema / task.
            system_prompt: Optional system instruction.
            expected_keys: Top-level keys expected (for prompt hinting).

        Returns:
            LLMResponse with both `content` (raw) and `parsed` (dict).
        """

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return a human-readable model identifier."""
