"""SDK adapter boundary for AgentLens.

Defines `AgentLensSDKProtocol`, `InMemorySDKAdapter` for unit testing, and
`OTelSDKAdapter` for exporting LangChain spans through the AgentLens OTel SDK.
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol

_SRC_DIR = Path(__file__).resolve().parents[3]
_DEFAULT_SDK_DIR = _SRC_DIR / "sdk"
_DEFAULT_DB_PATH = _SRC_DIR / "dashboard" / "agentlens_traces.db"


@dataclass
class SpanRecord:
    """In-memory representation of an AgentLens span (temporary placeholder)."""

    trace_id: str
    span_id: str
    parent_span_id: Optional[str]
    name: str
    kind: str  # e.g. "agent", "llm", "tool", "retriever", "chain"
    start_time: float
    end_time: Optional[float] = None
    duration_ms: Optional[float] = None
    status: str = "UNSET"  # "OK", "ERROR", or "UNSET"
    attributes: Dict[str, Any] = field(default_factory=dict)
    error_type: Optional[str] = None
    error_message: Optional[str] = None


class AgentLensSDKProtocol(Protocol):
    """Expected interface from Sumit's AgentLens SDK."""

    def start_trace(
        self, name: str, attributes: Optional[Dict[str, Any]] = None
    ) -> str:
        """Start a new trace and return its trace_id."""
        ...

    def start_span(
        self,
        name: str,
        kind: str,
        trace_id: str,
        parent_span_id: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Start a child span within a trace and return its span_id."""
        ...

    def end_span(
        self,
        span_id: str,
        status: str = "OK",
        attributes: Optional[Dict[str, Any]] = None,
        error: Optional[BaseException] = None,
    ) -> None:
        """Complete a span, recording status, attributes, and optional error."""
        ...

    def end_trace(
        self,
        trace_id: str,
        status: str = "OK",
        error: Optional[BaseException] = None,
    ) -> None:
        """Complete a trace."""
        ...


class InMemorySDKAdapter:
    """Temporary in-memory SDK adapter used until Sumit's SDK is integrated.

    Stores spans in memory so pipelines and tests can inspect trace hierarchy,
    latencies, statuses, and attributes without writing to DuckDB/Parquet.
    """

    def __init__(self) -> None:
        self._spans: Dict[str, SpanRecord] = {}
        self._traces: Dict[str, Dict[str, Any]] = {}

    def start_trace(
        self, name: str, attributes: Optional[Dict[str, Any]] = None
    ) -> str:
        trace_id = uuid.uuid4().hex
        self._traces[trace_id] = {
            "trace_id": trace_id,
            "name": name,
            "start_time": time.perf_counter(),
            "end_time": None,
            "status": "UNSET",
            "attributes": dict(attributes or {}),
        }
        return trace_id

    def start_span(
        self,
        name: str,
        kind: str,
        trace_id: str,
        parent_span_id: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> str:
        span_id = uuid.uuid4().hex[:16]
        record = SpanRecord(
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            name=name,
            kind=kind,
            start_time=time.perf_counter(),
            attributes=dict(attributes or {}),
        )
        self._spans[span_id] = record
        return span_id

    def end_span(
        self,
        span_id: str,
        status: str = "OK",
        attributes: Optional[Dict[str, Any]] = None,
        error: Optional[BaseException] = None,
    ) -> None:
        record = self._spans.get(span_id)
        if record is None:
            return
        now = time.perf_counter()
        record.end_time = now
        record.duration_ms = round((now - record.start_time) * 1000.0, 3)
        record.status = "ERROR" if error is not None else status
        if attributes:
            record.attributes.update(attributes)
        if error is not None:
            record.error_type = type(error).__name__
            record.error_message = str(error)

    def end_trace(
        self,
        trace_id: str,
        status: str = "OK",
        error: Optional[BaseException] = None,
    ) -> None:
        trace = self._traces.get(trace_id)
        if trace is None:
            return
        trace["end_time"] = time.perf_counter()
        trace["status"] = "ERROR" if error is not None else status

    def get_spans(self, trace_id: Optional[str] = None) -> List[SpanRecord]:
        spans = list(self._spans.values())
        if trace_id is not None:
            spans = [s for s in spans if s.trace_id == trace_id]
        return spans

    def export_json(self, trace_id: Optional[str] = None) -> str:
        spans = [asdict(s) for s in self.get_spans(trace_id)]
        return json.dumps(spans, indent=2, default=str)


class OTelSDKAdapter:
    """Adapter translating `AgentLensSDKProtocol` calls into OpenTelemetry spans."""

    def __init__(
        self,
        service_name: str = "agentlens-langchain",
        exporter: Optional[str] = None,
        sdk_path: Optional[str] = None,
    ) -> None:
        from opentelemetry import trace
        from opentelemetry.trace import Status, StatusCode

        sdk_root = Path(sdk_path) if sdk_path else _DEFAULT_SDK_DIR
        if str(sdk_root) not in sys.path:
            sys.path.insert(0, str(sdk_root))

        from agentlens import AgentLens, Attrs, SpanKind, get_run_id, get_session_id

        resolved_exporter = exporter or f"sqlite:///{_DEFAULT_DB_PATH}"

        self._trace = trace
        self._Status = Status
        self._StatusCode = StatusCode
        self._Attrs = Attrs
        self._SpanKind = SpanKind
        self._get_run_id = get_run_id
        self._get_session_id = get_session_id
        self._sdk = AgentLens(service_name=service_name, exporter=resolved_exporter)
        self._tracer = self._sdk.provider.get_tracer("agentlens.langchain")
        self._active_spans: Dict[str, Any] = {}
        self._span_starts: Dict[str, float] = {}
        self._trace_runs: Dict[str, str] = {}
        self._otel_trace_ids: Dict[str, str] = {}

    def _map_kind(self, kind: str) -> str:
        mapping = {
            "agent": self._SpanKind.AGENT_STEP.value,
            "chain": self._SpanKind.AGENT_STEP.value,
            "llm": self._SpanKind.LLM.value,
            "tool": self._SpanKind.TOOL.value,
            "retriever": self._SpanKind.RETRIEVAL.value,
        }
        return mapping.get(kind, self._SpanKind.AGENT_STEP.value)

    def start_trace(
        self, name: str, attributes: Optional[Dict[str, Any]] = None
    ) -> str:
        trace_id = uuid.uuid4().hex
        active_run = self._get_run_id()
        self._trace_runs[trace_id] = (
            active_run if active_run != "default-run" else f"{name}-{trace_id[:8]}"
        )
        return trace_id

    def start_span(
        self,
        name: str,
        kind: str,
        trace_id: str,
        parent_span_id: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> str:
        ctx = None
        if parent_span_id and parent_span_id in self._active_spans:
            ctx = self._trace.set_span_in_context(self._active_spans[parent_span_id])

        span = self._tracer.start_span(name=name, context=ctx)
        span.set_attribute(self._Attrs.SPAN_KIND, self._map_kind(kind))
        span.set_attribute(self._Attrs.RUN_ID, self._trace_runs.get(trace_id, trace_id))
        span.set_attribute(self._Attrs.SESSION_ID, self._get_session_id())
        for k, v in (attributes or {}).items():
            if isinstance(v, (str, int, float, bool)):
                span.set_attribute(k, v)

        span_id = format(span.get_span_context().span_id, "016x")
        otel_trace_id = format(span.get_span_context().trace_id, "032x")
        self._otel_trace_ids.setdefault(trace_id, otel_trace_id)
        self._active_spans[span_id] = span
        self._span_starts[span_id] = time.perf_counter()
        return span_id

    def resolve_trace_id(self, trace_id: str) -> str:
        """Return the exported OpenTelemetry 32-hex trace_id for a local trace handle."""
        return self._otel_trace_ids.get(trace_id, trace_id)

    def end_span(
        self,
        span_id: str,
        status: str = "OK",
        attributes: Optional[Dict[str, Any]] = None,
        error: Optional[BaseException] = None,
    ) -> None:
        span = self._active_spans.pop(span_id, None)
        t0 = self._span_starts.pop(span_id, None)
        if span is None:
            return
        if t0 is not None:
            span.set_attribute(
                self._Attrs.LATENCY_MS, round((time.perf_counter() - t0) * 1000.0, 3)
            )
        for k, v in (attributes or {}).items():
            if isinstance(v, (str, int, float, bool)):
                span.set_attribute(k, v)
        if error is not None:
            span.record_exception(error)
            span.set_attribute(self._Attrs.ERROR_TYPE, type(error).__name__)
            span.set_attribute(self._Attrs.ERROR_MESSAGE, str(error))
            span.set_status(self._Status(self._StatusCode.ERROR, str(error)))
        else:
            span.set_status(self._Status(self._StatusCode.OK))
        span.end()

    def end_trace(
        self,
        trace_id: str,
        status: str = "OK",
        error: Optional[BaseException] = None,
    ) -> None:
        self._sdk.flush()
