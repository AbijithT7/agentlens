"""SDK adapter boundary for AgentLens.

This module defines the interface (`AgentLensSDKProtocol`) expected from Sumit's
AgentLens SDK core, along with a temporary `InMemorySDKAdapter` test double.

Once Sumit's SDK is available, replace `InMemorySDKAdapter` with a thin wrapper
implementing `AgentLensSDKProtocol` without modifying `langchain_handler.py`.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Protocol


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
