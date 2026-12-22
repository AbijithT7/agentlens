"""Tests for deterministic failure scenarios."""

import pytest

from src.pipelines.react.instrumentation.langchain_handler import AgentLensCallbackHandler
from src.pipelines.react.instrumentation.sdk_adapter import InMemorySDKAdapter
from src.pipelines.rag_tool.rag_tool_agent import run_rag_tool_pipeline
from src.pipelines.react.react_agent import run_react_pipeline
from src.pipelines.react.tools import set_failure_mode


def test_tool_failure_invalid_params() -> None:
    """Test 2a: Deterministic invalid_params tool failure is captured."""
    set_failure_mode("invalid_params")
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_invalid_params")

    with pytest.raises(ValueError, match="Invalid booking_id"):
        run_react_pipeline(query="Check booking BK101.", callbacks=[handler])

    spans = sdk.get_spans(handler.last_trace_id)
    tool_spans = [s for s in spans if s.kind == "tool"]
    assert len(tool_spans) == 1
    assert tool_spans[0].status == "ERROR"
    assert tool_spans[0].error_type == "ValueError"
    assert "Invalid booking_id" in (tool_spans[0].error_message or "")


def test_tool_failure_timeout() -> None:
    """Test 2b: Deterministic timeout tool failure is captured."""
    set_failure_mode("timeout")
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_timeout")

    with pytest.raises(TimeoutError, match="timed out"):
        run_react_pipeline(query="Check booking BK101.", callbacks=[handler])

    spans = sdk.get_spans(handler.last_trace_id)
    tool_spans = [s for s in spans if s.kind == "tool"]
    assert len(tool_spans) == 1
    assert tool_spans[0].status == "ERROR"
    assert tool_spans[0].error_type == "TimeoutError"
    assert (tool_spans[0].duration_ms or 0.0) >= 40.0


def test_retry_then_succeed() -> None:
    """Test 3: Tool fails on attempt 1 and succeeds on attempt 2; both observable."""
    set_failure_mode("retry_then_succeed")
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_retry")

    result = run_react_pipeline(
        query="Check booking BK101.",
        callbacks=[handler],
        max_tool_retries=1,
    )

    assert "BK101" in result["response"]
    spans = sdk.get_spans(handler.last_trace_id)
    tool_spans = [s for s in spans if s.kind == "tool"]
    assert len(tool_spans) == 2

    assert tool_spans[0].status == "ERROR"
    assert tool_spans[0].attributes.get("tool.attempt") == 1
    assert tool_spans[1].status == "OK"
    assert tool_spans[1].attributes.get("tool.attempt") == 2


def test_irrelevant_retrieval_scenario() -> None:
    """Deterministic irrelevant retrieval returns low-score unrelated doc."""
    set_failure_mode("success")
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_irrelevant_rag")

    result = run_rag_tool_pipeline(
        query="Can I reschedule my flight BK101?",
        callbacks=[handler],
        irrelevant_retrieval=True,
    )

    assert result["retrieved_docs"] == ["baggage_policy"]
    retriever_spans = [
        s for s in sdk.get_spans(handler.last_trace_id) if s.kind == "retriever"
    ]
    assert retriever_spans[0].attributes["retriever.scores"] == [0.05]
