"""Model configuration boundary for AgentLens reference pipelines.

Separates model initialization from agent logic so pipelines can run against
local open-weight models (via Ollama) or a deterministic mock model for
offline testing without modifying instrumentation.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, List, Optional

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[3] / ".env")
except ImportError:
    pass

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class DeterministicMockChatModel(BaseChatModel):
    """Deterministic chat model for offline testing without a local LLM daemon.

    Cycles through a pre-configured list of AIMessage responses.
    """

    responses: List[AIMessage]
    _call_index: int = 0

    @property
    def _llm_type(self) -> str:
        return "deterministic-mock-chat"

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        idx = min(self._call_index, len(self.responses) - 1)
        self._call_index += 1
        msg = self.responses[idx]
        return ChatResult(generations=[ChatGeneration(message=msg)])


def get_chat_model(
    provider: Optional[str] = None,
    model_name: Optional[str] = None,
    mock_responses: Optional[List[AIMessage]] = None,
    temperature: float = 0.0,
) -> BaseChatModel:
    """Create a chat model from configuration.

    Args:
        provider: "gemini", "groq", "ollama", or "mock". Defaults to
                  AGENTLENS_MODEL_PROVIDER env var or "ollama".
        model_name: Model name (e.g., "gemini-3.5-flash-lite", "qwen/qwen3.8-27b",
                    "llama3.2"). Defaults to AGENTLENS_MODEL_NAME env var or "llama3.2".
        mock_responses: Pre-scripted AIMessage list when provider == "mock".
        temperature: Sampling temperature for live models.
    """
    resolved_provider = (
        provider or os.getenv("AGENTLENS_MODEL_PROVIDER", "ollama")
    ).lower()
    resolved_model = model_name or os.getenv("AGENTLENS_MODEL_NAME", "llama3.2")

    if resolved_provider == "mock":
        return DeterministicMockChatModel(
            responses=mock_responses
            or [AIMessage(content="Mock response: no scripted steps provided.")]
        )

    if resolved_provider == "ollama":
        from langchain_ollama import ChatOllama

        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        return ChatOllama(
            model=resolved_model,
            base_url=base_url,
            temperature=temperature,
        )

    if resolved_provider == "gemini":
        if not (os.getenv("GOOGLE_API_KEY") or "").strip():
            raise ValueError(
                "GOOGLE_API_KEY is not configured. Set it in .env or environment variables."
            )
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=model_name or os.getenv("AGENTLENS_MODEL_NAME", "gemini-3.5-flash-lite"),
            temperature=temperature,
        )

    if resolved_provider == "groq":
        if not (os.getenv("GROQ_API_KEY") or "").strip():
            raise ValueError(
                "GROQ_API_KEY is not configured. Set it in .env or environment variables."
            )
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=model_name or os.getenv("AGENTLENS_MODEL_NAME", "qwen/qwen3.8-27b"),
            temperature=temperature,
        )

    raise ValueError(
        f"Unsupported model provider '{resolved_provider}'. "
        "Use 'gemini', 'groq', 'ollama', or 'mock'."
    )
