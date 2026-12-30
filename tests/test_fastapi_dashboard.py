"""Tests for FastAPI backend, DuckDBSpanExporter, token tracking fix, and analytics."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from agentlens import AgentLens, run_context, trace_agent_step, trace_llm, trace_tool
from agentlens.exporters.duckdb_exporter import close_duckdb_connection
from src.dashboard.backend.fastapi_app import create_app


def _make_client(tmp_path: Path, seed: bool = True) -> tuple[TestClient, Path]:
    live_db = tmp_path / "live_traces.duckdb"
    app = create_app(live_db_path=live_db, seed_if_empty=seed)
    return TestClient(app), live_db


def test_duckdb_exporter_writes_nested_spans(tmp_path: Path) -> None:
    db_file = tmp_path / "sdk_duckdb.duckdb"
    try:
        lens = AgentLens(service_name="test-duckdb-sdk", exporter=f"duckdb:///{db_file}")

        @trace_tool(name="check_device")
        def check_device(device_id: str) -> dict:
            return {"device_id": device_id, "status": "ACTIVE"}

        @trace_llm(model="gpt-4o", provider="openai")
        def call_llm(prompt: str) -> dict:
            return {"content": "OK", "input_tokens": 120, "output_tokens": 30}

        @trace_agent_step(name="agent_root")
        def run_agent() -> str:
            call_llm("check")
            check_device("SM-S938B")
            return "done"

        with run_context(run_id="run-duckdb-test", session_id="sess-1"):
            assert run_agent() == "done"
        lens.flush()

        from agentlens.exporters.duckdb_exporter import get_duckdb_connection

        conn, lock = get_duckdb_connection(db_file)
        with lock:
            rows = conn.execute(
                "SELECT span_id, parent_span_id, span_kind, input_tokens, output_tokens, cost_usd "
                "FROM spans WHERE run_id = 'run-duckdb-test'"
            ).fetchall()

        assert len(rows) == 3
        span_ids = {r[0] for r in rows}
        roots = [r for r in rows if r[1] is None]
        assert len(roots) == 1
        for r in rows:
            if r[1] is not None:
                assert r[1] in span_ids
        llm_rows = [r for r in rows if r[2] == "llm"]
        assert llm_rows[0][3] == 120
        assert llm_rows[0][4] == 30
        assert llm_rows[0][5] > 0
    finally:
        close_duckdb_connection(db_file)


def test_health_and_seeded_runs_and_traces(tmp_path: Path) -> None:
    client, live_db = _make_client(tmp_path, seed=True)
    try:
        health = client.get("/api/health")
        assert health.status_code == 200
        h_data = health.json()
        assert h_data["status"] == "ok"
        assert h_data["backend"] == "fastapi"
        assert h_data["live_db_connected"] is True
        assert h_data["live_span_count"] > 0
        assert h_data["eval_db_available"] is True

        runs_res = client.get("/api/runs")
        assert runs_res.status_code == 200
        runs = runs_res.json()["runs"]
        run_ids = {r["run_id"] for r in runs}
        assert {"run-baseline-v1", "run-multimodal-v2"}.issubset(run_ids)

        traces_res = client.get("/api/runs/run-baseline-v1/traces")
        assert traces_res.status_code == 200
        traces = traces_res.json()["traces"]
        assert len(traces) >= 2

        trace_id = traces[0]["trace_id"]
        detail_res = client.get(f"/api/traces/{trace_id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["trace_id"] == trace_id
        assert detail["span_count"] >= 3
        assert detail["spans"][0]["depth"] == 0
        assert any(s["depth"] >= 1 for s in detail["spans"])
        assert detail["total_tokens"] > 0
    finally:
        close_duckdb_connection(live_db)


def test_invalid_requests_and_404_handling(tmp_path: Path) -> None:
    client, live_db = _make_client(tmp_path, seed=True)
    try:
        assert client.get("/api/traces/nonexistent-trace-id").status_code == 404
        assert client.post("/api/run_custom", json={"prompt": "   "}).status_code == 422
        assert client.post("/api/demo/run", json={"pipeline": "unknown_pipe"}).status_code == 422
        assert client.get("/api/analytics/compare?run_a=missing_a&run_b=missing_b").status_code == 404
    finally:
        close_duckdb_connection(live_db)


def test_demo_run_and_custom_prompt_duckdb_persistence(tmp_path: Path) -> None:
    client, live_db = _make_client(tmp_path, seed=False)
    try:
        demo_res = client.post(
            "/api/demo/run",
            json={"pipeline": "react", "run_id": "run-demo-a", "session_id": "s1"},
        )
        assert demo_res.status_code == 200
        assert demo_res.json()["run_id"] == "run-demo-a"

        custom_res = client.post(
            "/api/run_custom",
            json={"prompt": "Check booking BK101", "pipeline": "rag", "provider": "mock"},
        )
        assert custom_res.status_code == 200
        c_data = custom_res.json()
        assert c_data["pipeline"] == "rag"
        assert c_data["trace_id"]
        assert c_data["response"]

        trace_res = client.get(f"/api/traces/{c_data['trace_id']}")
        assert trace_res.status_code == 200
        spans = trace_res.json()["spans"]
        assert len(spans) >= 4
        assert any(s["span_kind"] == "retrieval" for s in spans)

        cmp_res = client.get(
            f"/api/analytics/compare?run_a=run-demo-a&run_b={c_data['run_id']}"
        )
        assert cmp_res.status_code == 200
        cmp_data = cmp_res.json()
        assert cmp_data["run_a"]["run_id"] == "run-demo-a"
        assert cmp_data["run_b"]["run_id"] == c_data["run_id"]
        assert "avg_latency_ms" in cmp_data["deltas"]
    finally:
        close_duckdb_connection(live_db)


def test_token_tracking_alignment_both_keys(tmp_path: Path) -> None:
    from langchain_core.messages import AIMessage, HumanMessage

    from src.pipelines.react.instrumentation import (
        AgentLensCallbackHandler,
        InMemorySDKAdapter,
        instrument_langchain,
    )
    from src.pipelines.react.model_config import DeterministicMockChatModel

    # 1. InMemorySDKAdapter records both llm.* and agentlens.tokens.*
    mem_sdk = InMemorySDKAdapter()
    mem_handler = AgentLensCallbackHandler(sdk=mem_sdk, trace_name="tok_align")
    mock_llm = DeterministicMockChatModel(
        responses=[
            AIMessage(
                content="Done",
                usage_metadata={"input_tokens": 210, "output_tokens": 45, "total_tokens": 255},
            )
        ]
    )
    mock_llm.invoke([HumanMessage(content="Hello")], config={"callbacks": [mem_handler]})
    llm_span = [s for s in mem_sdk.get_spans(mem_handler.last_trace_id) if s.kind == "llm"][0]
    assert llm_span.attributes["llm.input_tokens"] == 210
    assert llm_span.attributes["llm.output_tokens"] == 45
    assert llm_span.attributes["agentlens.tokens.input"] == 210
    assert llm_span.attributes["agentlens.tokens.output"] == 45

    # 2. FastAPI + DuckDB store surfaces those tokens in trace detail
    live_db = tmp_path / "tok_duckdb.duckdb"
    try:
        app = create_app(live_db_path=live_db, seed_if_empty=False)
        client = TestClient(app)
        handler = instrument_langchain(exporter=f"duckdb:///{live_db}", trace_name="tok_otel")
        mock_llm2 = DeterministicMockChatModel(
            responses=[
                AIMessage(
                    content="Done",
                    usage_metadata={"input_tokens": 300, "output_tokens": 50, "total_tokens": 350},
                )
            ]
        )
        mock_llm2.invoke([HumanMessage(content="Hi")], config={"callbacks": [handler]})
        detail = client.get(f"/api/traces/{handler.last_trace_id}").json()
        assert detail["total_tokens"] == 350
    finally:
        close_duckdb_connection(live_db)


def test_eval_analytics_endpoint_reads_benchmark_db(tmp_path: Path) -> None:
    client, live_db = _make_client(tmp_path, seed=False)
    try:
        res = client.get("/api/analytics/eval")
        assert res.status_code == 200
        data = res.json()
        assert data["available"] is True
        assert data["threshold"] == 0.60
        assert data["total_eval_records"] == 500
        assert data["total_mock_spans"] == 15
        assert len(data["models"]) == 5
        assert len(data["scenarios"]) == 4
    finally:
        close_duckdb_connection(live_db)


def test_custom_mock_and_missing_key_errors(tmp_path: Path, monkeypatch) -> None:
    client, live_db = _make_client(tmp_path, seed=False)
    try:
        mock_res = client.post(
            "/api/run_custom",
            json={"prompt": "Check booking BK101", "pipeline": "react", "provider": "mock"},
        )
        assert mock_res.status_code == 200
        m_data = mock_res.json()
        assert m_data["execution_mode"] == "mock"
        assert m_data["model_name"] == "DeterministicMockChatModel"
        assert m_data["cost_usd"] is None
        assert m_data["total_tokens"] is None

        # Missing keys must fail explicitly, never silently fall back to Mock
        monkeypatch.setenv("GOOGLE_API_KEY", "")
        err_g = client.post(
            "/api/run_custom",
            json={"prompt": "Hello", "pipeline": "rag", "provider": "gemini"},
        )
        assert err_g.status_code == 400
        assert "GOOGLE_API_KEY" in err_g.json()["detail"]

        monkeypatch.setenv("GROQ_API_KEY", "")
        err_q = client.post(
            "/api/run_custom",
            json={"prompt": "Hello", "pipeline": "react", "provider": "groq"},
        )
        assert err_q.status_code == 400
        assert "GROQ_API_KEY" in err_q.json()["detail"]
    finally:
        close_duckdb_connection(live_db)


def test_custom_live_gemini_and_groq_via_fastapi(tmp_path: Path) -> None:
    import os
    import pytest

    if not os.getenv("GOOGLE_API_KEY") or not os.getenv("GROQ_API_KEY"):
        pytest.skip("GOOGLE_API_KEY and GROQ_API_KEY required for live FastAPI provider test")

    client, live_db = _make_client(tmp_path, seed=False)
    try:
        # 1. Live Gemini on RAG + Tool
        g_res = client.post(
            "/api/run_custom",
            json={
                "prompt": "Check booking BK101 and tell me the rescheduling policy.",
                "pipeline": "rag",
                "provider": "gemini",
            },
        )
        assert g_res.status_code == 200, g_res.text
        g_data = g_res.json()
        assert g_data["execution_mode"] == "live_api"
        assert g_data["provider"] == "gemini"
        assert g_data["model_name"] == "gemini-3.5-flash-lite"
        assert g_data["response"]
        assert g_data["total_tokens"] and g_data["total_tokens"] > 0
        assert g_data["cost_usd"] and g_data["cost_usd"] > 0
        assert g_data["latency_ms"] and g_data["latency_ms"] > 0

        g_trace = client.get(f"/api/traces/{g_data['trace_id']}").json()
        g_kinds = {s["span_kind"] for s in g_trace["spans"]}
        assert {"llm", "retrieval", "tool"}.issubset(g_kinds)

        # 2. Live Groq on ReAct
        q_res = client.post(
            "/api/run_custom",
            json={
                "prompt": "Check booking BK101.",
                "pipeline": "react",
                "provider": "groq",
            },
        )
        assert q_res.status_code == 200, q_res.text
        q_data = q_res.json()
        assert q_data["execution_mode"] == "live_api"
        assert q_data["provider"] == "groq"
        assert q_data["model_name"] == "qwen/qwen3.8-27b"
        assert q_data["response"]
        assert q_data["total_tokens"] and q_data["total_tokens"] > 0
        assert q_data["cost_usd"] and q_data["cost_usd"] > 0
        assert q_data["latency_ms"] and q_data["latency_ms"] > 0

        q_trace = client.get(f"/api/traces/{q_data['trace_id']}").json()
        q_kinds = {s["span_kind"] for s in q_trace["spans"]}
        assert {"llm", "tool"}.issubset(q_kinds)
    finally:
        close_duckdb_connection(live_db)


def test_delete_single_bulk_and_all_runs(tmp_path: Path) -> None:
    client, live_db = _make_client(tmp_path, seed=False)
    try:
        # Create 3 distinct runs
        client.post("/api/demo/run", json={"pipeline": "react", "run_id": "run-del-1", "session_id": "s1"})
        client.post("/api/demo/run", json={"pipeline": "rag", "run_id": "run-del-2", "session_id": "s2"})
        client.post("/api/demo/run", json={"pipeline": "failure", "run_id": "run-del-3", "session_id": "s3"})

        assert len(client.get("/api/runs").json()["runs"]) == 3

        # 1. Delete one by one
        res_one = client.delete("/api/runs/run-del-1")
        assert res_one.status_code == 200
        assert res_one.json()["deleted_runs"] == 1
        assert res_one.json()["deleted_spans"] > 0
        remaining = {r["run_id"] for r in client.get("/api/runs").json()["runs"]}
        assert remaining == {"run-del-2", "run-del-3"}

        # Missing run returns 404
        assert client.delete("/api/runs/nonexistent-run").status_code == 404

        # Empty bulk delete returns 400
        assert client.post("/api/runs/delete", json={"run_ids": [], "delete_all": False}).status_code == 400

        # 2. Bulk delete selected runs
        res_bulk = client.post("/api/runs/delete", json={"run_ids": ["run-del-2"]})
        assert res_bulk.status_code == 200
        assert res_bulk.json()["deleted_runs"] == 1
        remaining = {r["run_id"] for r in client.get("/api/runs").json()["runs"]}
        assert remaining == {"run-del-3"}

        # 3. Delete all remaining runs
        res_all = client.post("/api/runs/delete", json={"delete_all": True})
        assert res_all.status_code == 200
        assert res_all.json()["deleted_runs"] == 1
        assert client.get("/api/runs").json()["runs"] == []

        # Deleting all when already empty succeeds cleanly with 0 deleted
        res_empty = client.delete("/api/runs?all=true")
        assert res_empty.status_code == 200
        assert res_empty.json()["deleted_runs"] == 0
        assert res_empty.json()["deleted_spans"] == 0
    finally:
        close_duckdb_connection(live_db)
