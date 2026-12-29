"""DuckDB OpenTelemetry SpanExporter for AgentLens analytical trace storage."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import threading
from typing import Any, Dict, Sequence

import duckdb
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from agentlens.schema import Attrs

_CONN_LOCK = threading.RLock()
_CONN_POOL: Dict[Path, duckdb.DuckDBPyConnection] = {}


def get_duckdb_connection(db_path: str | Path) -> tuple[duckdb.DuckDBPyConnection, threading.RLock]:
    """Return a shared thread-safe DuckDB connection for a file path to avoid file locks."""
    resolved = Path(db_path).resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with _CONN_LOCK:
        conn = _CONN_POOL.get(resolved)
        if conn is None:
            conn = duckdb.connect(str(resolved))
            _CONN_POOL[resolved] = conn
        return conn, _CONN_LOCK


def close_duckdb_connection(db_path: str | Path) -> None:
    """Close and evict a cached DuckDB connection (used during cleanup/tests)."""
    resolved = Path(db_path).resolve()
    with _CONN_LOCK:
        conn = _CONN_POOL.pop(resolved, None)
        if conn is not None:
            conn.close()


def _format_trace_id(trace_id: int) -> str:
    return format(trace_id, "032x")


def _format_span_id(span_id: int) -> str:
    return format(span_id, "016x")


def _first_int(attrs: Dict[str, Any], *keys: str) -> int:
    for k in keys:
        val = attrs.get(k)
        if val is not None:
            try:
                return int(val)
            except (TypeError, ValueError):
                pass
    return 0


def _first_float(attrs: Dict[str, Any], *keys: str) -> float:
    for k in keys:
        val = attrs.get(k)
        if val is not None:
            try:
                return float(val)
            except (TypeError, ValueError):
                pass
    return 0.0


def _first_str(attrs: Dict[str, Any], *keys: str) -> str | None:
    for k in keys:
        val = attrs.get(k)
        if val is not None and str(val) != "":
            return str(val)
    return None


class DuckDBSpanExporter(SpanExporter):
    """Persists OpenTelemetry spans and extracted analytical fields into DuckDB."""

    def __init__(self, db_path: str = "database/agentlens_traces.duckdb") -> None:
        self.db_path = str(db_path)
        self._init_db()

    def _init_db(self) -> None:
        conn, lock = get_duckdb_connection(self.db_path)
        with lock:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS spans (
                    span_id VARCHAR PRIMARY KEY,
                    trace_id VARCHAR NOT NULL,
                    parent_span_id VARCHAR,
                    name VARCHAR NOT NULL,
                    service_name VARCHAR NOT NULL,
                    span_kind VARCHAR NOT NULL,
                    run_id VARCHAR NOT NULL,
                    session_id VARCHAR NOT NULL,
                    start_time_ns BIGINT NOT NULL,
                    end_time_ns BIGINT NOT NULL,
                    latency_ms DOUBLE NOT NULL,
                    status_code VARCHAR NOT NULL,
                    status_message VARCHAR,
                    model_name VARCHAR,
                    provider VARCHAR,
                    tool_name VARCHAR,
                    input_tokens BIGINT NOT NULL DEFAULT 0,
                    output_tokens BIGINT NOT NULL DEFAULT 0,
                    cost_usd DOUBLE NOT NULL DEFAULT 0.0,
                    error_type VARCHAR,
                    attributes_json VARCHAR NOT NULL,
                    created_at VARCHAR NOT NULL
                )
                """
            )

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        if not spans:
            return SpanExportResult.SUCCESS

        rows = []
        now_iso = datetime.now(timezone.utc).isoformat()
        for span in spans:
            ctx = span.get_span_context()
            trace_id = _format_trace_id(ctx.trace_id)
            span_id = _format_span_id(ctx.span_id)
            parent_span_id = (
                _format_span_id(span.parent.span_id) if span.parent is not None else None
            )

            attrs: Dict[str, Any] = dict(span.attributes) if span.attributes else {}
            start_ns = int(span.start_time or 0)
            end_ns = int(span.end_time or start_ns)
            latency_ms = float(
                attrs.get(Attrs.LATENCY_MS, (end_ns - start_ns) / 1_000_000.0)
            )

            service_name = "unknown-service"
            if span.resource and span.resource.attributes:
                service_name = str(
                    span.resource.attributes.get("service.name", service_name)
                )

            in_tokens = _first_int(attrs, Attrs.TOKENS_INPUT, "llm.input_tokens")
            out_tokens = _first_int(attrs, Attrs.TOKENS_OUTPUT, "llm.output_tokens")
            cost_usd = _first_float(attrs, Attrs.COST_USD)
            model_name = _first_str(attrs, Attrs.MODEL_NAME, "llm.model")
            provider = _first_str(attrs, Attrs.MODEL_PROVIDER)
            tool_name = _first_str(attrs, Attrs.TOOL_NAME, "tool.name")
            error_type = _first_str(attrs, Attrs.ERROR_TYPE)

            rows.append(
                (
                    span_id,
                    trace_id,
                    parent_span_id,
                    span.name,
                    service_name,
                    str(attrs.get(Attrs.SPAN_KIND, "unknown")),
                    str(attrs.get(Attrs.RUN_ID, "default-run")),
                    str(attrs.get(Attrs.SESSION_ID, "default-session")),
                    start_ns,
                    end_ns,
                    round(latency_ms, 3),
                    span.status.status_code.name,
                    span.status.description,
                    model_name,
                    provider,
                    tool_name,
                    in_tokens,
                    out_tokens,
                    round(cost_usd, 8),
                    error_type,
                    json.dumps(attrs, default=str),
                    now_iso,
                )
            )

        conn, lock = get_duckdb_connection(self.db_path)
        with lock:
            conn.executemany(
                """
                INSERT OR REPLACE INTO spans (
                    span_id, trace_id, parent_span_id, name, service_name,
                    span_kind, run_id, session_id, start_time_ns, end_time_ns,
                    latency_ms, status_code, status_message, model_name, provider,
                    tool_name, input_tokens, output_tokens, cost_usd, error_type,
                    attributes_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True
