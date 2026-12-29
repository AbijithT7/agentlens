"""Optional live-model integration tests (auto-skipped if no API key)."""

import os

import pytest

from src.pipelines.react.instrumentation.langchain_handler import (
    AgentLensCallbackHandler,
)
from src.pipelines.react.instrumentation.sdk_adapter import InMemorySDKAdapter
from src.pipelines.react.model_config import get_chat_model
from src.pipelines.react.react_agent import run_react_pipeline


@pytest.mark.skipif(
    not os.getenv("GOOGLE_API_KEY"),
    reason="GOOGLE_API_KEY not set; skipping live Gemini test",
)
def test_live_gemini_tokens_and_cost() -> None:
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="live_gemini_test")
    llm = get_chat_model(provider="gemini", model_name="gemini-3.5-flash-lite")

    res = run_react_pipeline(
        query="Check booking BK101.",
        model=llm,
        callbacks=[handler],
    )
    assert res["response"]
    llm_spans = [s for s in sdk.get_spans(handler.last_trace_id) if s.kind == "llm"]
    assert len(llm_spans) >= 1
    assert llm_spans[0].attributes.get("llm.input_tokens", 0) > 0
    assert llm_spans[0].attributes.get("llm.output_tokens", 0) > 0
    assert "agentlens.cost.usd" in llm_spans[0].attributes


@pytest.mark.skipif(
    not os.getenv("GROQ_API_KEY"),
    reason="GROQ_API_KEY not set; skipping live Groq test",
)
def test_live_groq_tokens_and_cost() -> None:
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="live_groq_test")
    llm = get_chat_model(provider="groq", model_name="qwen/qwen3.8-27b")

    res = run_react_pipeline(
        query="Check booking BK101.",
        model=llm,
        callbacks=[handler],
    )
    assert res["response"]
    llm_spans = [s for s in sdk.get_spans(handler.last_trace_id) if s.kind == "llm"]
    assert len(llm_spans) >= 1
    assert llm_spans[0].attributes.get("llm.input_tokens", 0) > 0
    assert llm_spans[0].attributes.get("llm.output_tokens", 0) > 0
    assert "agentlens.cost.usd" in llm_spans[0].attributes
