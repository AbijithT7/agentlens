"""Tests for newly integrated RAG TF-IDF/chunking, OTelSDKAdapter, cost, and /api/run_custom."""

from __future__ import annotations

import importlib
import json
import sqlite3
from pathlib import Path

from langchain_core.messages import AIMessage

from src.pipelines.rag_tool.rag_tool_agent import run_rag_tool_pipeline
from src.pipelines.react.instrumentation import (
    AgentLensCallbackHandler,
    InMemorySDKAdapter,
    instrument_langchain,
)
from src.pipelines.react.model_config import DeterministicMockChatModel
from src.pipelines.react.samsung_tools import retrieve_samsung_policy


def test_rag_chunking_and_markdown_support(tmp_path: Path) -> None:
    long_doc = (
        "Samsung Care+ screen replacement policy. " * 25
    ).strip()  # > 400 chars to exercise chunking
    (tmp_path / "care_plus.md").write_text(long_doc, encoding="utf-8")
    (tmp_path / "unrelated.txt").write_text("Baggage allowance 15kg.", encoding="utf-8")

    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_chunked_rag")
    result = run_rag_tool_pipeline(
        query="Samsung Care+ screen replacement",
        callbacks=[handler],
        docs_dir=str(tmp_path),
    )
    assert any(doc_id.startswith("care_plus#chunk_") for doc_id in result["retrieved_docs"])


def test_retrieve_samsung_policy_tool() -> None:
    payload = json.loads(retrieve_samsung_policy.invoke({"query": "SmartThings TV offline"}))
    assert payload["doc_id"] == "DOC-ST-02"
    assert payload["relevance_score"] > 0


def test_llm_cost_attribute_recorded_on_usage_metadata() -> None:
    sdk = InMemorySDKAdapter()
    handler = AgentLensCallbackHandler(sdk=sdk, trace_name="test_cost")
    mock_llm = DeterministicMockChatModel(
        responses=[
            AIMessage(
                content="Checked.",
                usage_metadata={"input_tokens": 1000, "output_tokens": 500, "total_tokens": 1500},
            )
        ]
    )
    # Trigger on_chat_model_start / on_llm_end via LangChain runnable
    from langchain_core.messages import HumanMessage

    mock_llm.invoke([HumanMessage(content="Hi")], config={"callbacks": [handler]})
    spans = sdk.get_spans(handler.last_trace_id)
    llm_spans = [s for s in spans if s.kind == "llm"]
    assert len(llm_spans) == 1
    assert llm_spans[0].attributes["llm.input_tokens"] == 1000
    assert llm_spans[0].attributes["llm.output_tokens"] == 500
    # Mock / unknown models must NOT invent pricing
    assert "agentlens.cost.usd" not in llm_spans[0].attributes


def test_otel_sdk_adapter_writes_to_sqlite(tmp_path: Path) -> None:
    db_file = tmp_path / "otel_test.db"
    handler = instrument_langchain(exporter=f"sqlite:///{db_file}", trace_name="otel_rag_test")
    result = run_rag_tool_pipeline(query="Reschedule BK101", callbacks=[handler])
    assert result["response"]

    with sqlite3.connect(db_file) as conn:
        count = conn.execute("SELECT COUNT(*) FROM spans").fetchone()[0]
    assert count >= 4


def test_dashboard_run_custom_endpoint(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "dash_test.db"
    monkeypatch.setenv("AGENTLENS_DB_PATH", str(db_file))
    import src.dashboard.backend.app as dash_app

    importlib.reload(dash_app)
    client = dash_app.app.test_client()

    bad = client.post("/api/run_custom", json={"prompt": "   "})
    assert bad.status_code == 400

    res_rag = client.post(
        "/api/run_custom",
        json={"prompt": "Check booking BK101", "pipeline": "rag", "provider": "mock"},
    )
    assert res_rag.status_code == 200
    data_rag = res_rag.get_json()
    assert data_rag["pipeline"] == "rag"
    assert data_rag["trace_id"]

    res_react = client.post(
        "/api/run_custom",
        json={"prompt": "Check booking BK101", "pipeline": "react", "provider": "mock"},
    )
    assert res_react.status_code == 200
    data_react = res_react.get_json()
    assert data_react["pipeline"] == "react"
    assert data_react["trace_id"]
