"""One small interface for every model provider, so the rest of the code does
not care whether it is talking to OpenAI, Claude, a local Ollama model or the
offline mock used in tests."""

from __future__ import annotations

import os
from typing import Protocol


class LLM(Protocol):
    name: str
    model: str

    def complete(self, system: str, messages: list[dict[str, str]]) -> str: ...


class OpenAICompatible:
    """OpenAI's API, and anything that speaks the same protocol (Ollama does)."""

    def __init__(self, model: str, name: str = "openai", **client_kwargs):
        from openai import OpenAI

        self.client = OpenAI(**client_kwargs)
        self.model, self.name = model, name

    def complete(self, system, messages):
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[{"role": "system", "content": system}, *messages],
        )
        return response.choices[0].message.content or ""


class AnthropicChat:
    def __init__(self, model: str):
        import anthropic

        self.client = anthropic.Anthropic()
        self.model, self.name = model, "anthropic"

    def complete(self, system, messages):
        response = self.client.messages.create(
            model=self.model, max_tokens=1500, temperature=0, system=system, messages=messages
        )
        return "".join(block.text for block in response.content if block.type == "text")


def get_llm(provider: str | None = None, model: str | None = None) -> LLM:
    provider = (provider or os.getenv("TRIAGE_PROVIDER", "mock")).lower()
    model = model or os.getenv("TRIAGE_MODEL")

    if provider == "mock":
        from .mock_llm import MockLLM

        return MockLLM()
    if provider == "ollama":
        return OpenAICompatible(
            model or "llama3.1",
            name="ollama",
            api_key="ollama",
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        )
    if not model:
        raise SystemExit(
            f"Set TRIAGE_MODEL (or --model) to a {provider} model name, "
            "for example one from your provider's current model list."
        )
    if provider == "openai":
        return OpenAICompatible(model)
    if provider == "anthropic":
        return AnthropicChat(model)
    raise SystemExit(f"Unknown provider '{provider}'. Use mock, openai, anthropic or ollama.")
