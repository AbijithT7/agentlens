"""Tests for AgentLensCallbackHandler trace hierarchy and metadata."""

from src.pipelines.react.instrumentation.langchain_handler import AgentLensCallbackHandler
from src.pipelines.react.instrumentation.sdk_adapter import InMemorySDKAdapter
from src.pipelines.react.react_agent import run_react_pipeline
from src.pipelines.react.tools import set_failure_mode


def test_trace_hierarchy_and_durations() -> None:
    """Test 5: Same trace_id, valid parent_span_id, valid start/end/duration."""
    set_failure_mode("success")
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_hierarchy")

    run_react_pipeline(
        query="Check booking BK101.",
        callbacks=[handler],
    )

    trace_id = handler.last_trace_id
    assert trace_id is not None
    spans = sdk.get_spans(trace_id)
    assert len(spans) >= 4  # 1 agent + 2 llm + 1 tool

    span_ids = {s.span_id for s in spans}
    root_spans = [s for s in spans if s.parent_span_id is None]
    assert len(root_spans) == 1
    assert root_spans[0].kind == "agent"

    for span in spans:
        assert span.trace_id == trace_id
        if span.parent_span_id is not None:
            assert span.parent_span_id in span_ids
        assert span.end_time is not None
        assert span.end_time >= span.start_time
        assert span.duration_ms is not None
        assert span.duration_ms >= 0.0


def test_sensitive_io_excluded_by_default() -> None:
    """Tool input/output should not be captured unless capture_io=True."""
    set_failure_mode("success")
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, capture_io=False)

    run_react_pipeline(query="Check booking BK101.", callbacks=[handler])

    tool_spans = [s for s in sdk.get_spans(handler.last_trace_id) if s.kind == "tool"]
    assert len(tool_spans) == 1
    assert "tool.input" not in tool_spans[0].attributes
    assert "tool.output" not in tool_spans[0].attributes
