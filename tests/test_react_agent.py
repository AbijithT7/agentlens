"""Tests for ReAct and RAG + Tool reference pipelines."""

from src.pipelines.react.instrumentation.langchain_handler import AgentLensCallbackHandler
from src.pipelines.react.instrumentation.sdk_adapter import InMemorySDKAdapter
from src.pipelines.rag_tool.rag_tool_agent import run_rag_tool_pipeline
from src.pipelines.react.react_agent import run_react_pipeline
from src.pipelines.react.tools import set_failure_mode


def test_successful_react_execution() -> None:
    """Test 1: Customer query -> booking tool -> response -> spans captured."""
    set_failure_mode("success")
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_react_success")

    result = run_react_pipeline(
        query="I want to reschedule my flight from Chennai to Delhi. Check BK101.",
        callbacks=[handler],
    )

    assert "BK101" in result["response"]
    spans = sdk.get_spans(handler.last_trace_id)
    kinds = {s.kind for s in spans}
    assert "agent" in kinds
    assert "llm" in kinds
    assert "tool" in kinds
    assert all(s.status == "OK" for s in spans)


def test_rag_tool_execution() -> None:
    """Test 4: Relevant docs retrieved, retrieval/tool/LLM spans generated."""
    set_failure_mode("success")
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_rag_tool")

    result = run_rag_tool_pipeline(
        query="Can I reschedule my flight BK101 from Chennai to Delhi?",
        callbacks=[handler],
    )

    assert "rescheduling_policy" in result["retrieved_docs"]
    spans = sdk.get_spans(handler.last_trace_id)
    kinds = {s.kind for s in spans}
    assert {"agent", "retriever", "llm", "tool"}.issubset(kinds)

    retriever_spans = [s for s in spans if s.kind == "retriever"]
    assert len(retriever_spans) == 1
    assert "rescheduling_policy" in retriever_spans[0].attributes["retriever.doc_ids"]
    assert "retriever.scores" in retriever_spans[0].attributes
