"""Pydantic v2 request and response schemas for the AgentLens FastAPI backend."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class HealthResponse(BaseModel):
    status: str
    backend: str = "fastapi"
    live_db_path: str
    live_db_connected: bool
    live_span_count: int
    eval_db_path: str
    eval_db_available: bool


class RunSummary(BaseModel):
    run_id: str
    trace_count: int
    span_count: int
    error_spans: int
    status: Literal["OK", "ERROR"]
    total_tokens: int
    total_cost_usd: float
    avg_latency_ms: Optional[float] = None
    latest_at: Optional[str] = None


class RunsListResponse(BaseModel):
    runs: List[RunSummary]


class DeleteRunsRequest(BaseModel):
    run_ids: List[str] = Field(default_factory=list)
    delete_all: bool = False


class DeleteRunsResponse(BaseModel):
    deleted_runs: int
    deleted_spans: int
    run_ids: List[str] = Field(default_factory=list)


class TraceSummary(BaseModel):
    trace_id: str
    run_id: str
    session_id: str
    root_name: str
    service_name: str
    span_count: int
    duration_ms: float
    total_cost_usd: float
    total_tokens: int
    status: Literal["OK", "ERROR"]
    kinds: Dict[str, int]
    created_at: str


class RunTracesResponse(BaseModel):
    run_id: str
    traces: List[TraceSummary]


class SpanDetail(BaseModel):
    span_id: str
    trace_id: str
    parent_span_id: Optional[str] = None
    name: str
    service_name: str
    span_kind: str
    run_id: str
    session_id: str
    start_offset_ms: float
    duration_ms: float
    latency_ms: float
    status_code: str
    status_message: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    attributes: Dict[str, Any] = Field(default_factory=dict)
    depth: int = 0


class TraceDetailResponse(BaseModel):
    trace_id: str
    run_id: str
    session_id: str
    total_duration_ms: float
    total_cost_usd: float
    total_tokens: int
    span_count: int
    spans: List[SpanDetail]


class DemoRunRequest(BaseModel):
    pipeline: Literal["multimodal", "rag", "react", "failure"] = "multimodal"
    run_id: Optional[str] = None
    session_id: Optional[str] = None


class DemoRunResponse(BaseModel):
    run_id: str
    session_id: str
    status: str
    output: Optional[str] = None
    error: Optional[str] = None


class CustomRunRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)
    pipeline: Literal["rag", "react"] = "rag"
    provider: Literal["mock", "gemini", "groq", "ollama"] = "mock"

    @field_validator("prompt")
    @classmethod
    def prompt_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Prompt cannot be empty.")
        return stripped


class CustomRunResponse(BaseModel):
    response: str
    trace_id: Optional[str] = None
    run_id: str
    pipeline: str
    provider: str
    model_name: str
    execution_mode: Literal["mock", "live_api"]
    status: str = "OK"
    latency_ms: Optional[float] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    cost_usd: Optional[float] = None


class EvalModelSummary(BaseModel):
    model_name: str
    model_id: str
    total_records: int
    valid_retrievals: int
    excluded_failures: int
    tp: int
    tn: int
    fp: int
    fn: int
    accuracy_at_0_60: float
    avg_simulated_latency_ms: float
    roc_auc: Optional[float] = None
    pr_average_precision: Optional[float] = None
    precision: Optional[float] = None
    recall: Optional[float] = None
    f1_score: Optional[float] = None


class EvalScenarioSummary(BaseModel):
    scenario: str
    synthetic_eval_count: int
    avg_simulated_eval_ms: float
    mock_trace_count: Optional[int] = None
    avg_measured_mock_ms: Optional[float] = None


class EvalAnalyticsResponse(BaseModel):
    available: bool
    source_db: str
    threshold: float = 0.60
    total_eval_records: int = 0
    total_mock_spans: int = 0
    models: List[EvalModelSummary] = Field(default_factory=list)
    scenarios: List[EvalScenarioSummary] = Field(default_factory=list)


class RunMetricsSnapshot(BaseModel):
    run_id: str
    trace_count: int
    span_count: int
    error_spans: int
    success_rate: Optional[float] = None
    error_rate: Optional[float] = None
    avg_latency_ms: Optional[float] = None
    p50_latency_ms: Optional[float] = None
    p95_latency_ms: Optional[float] = None
    total_tokens: int
    total_cost_usd: float


class RunComparisonResponse(BaseModel):
    run_a: RunMetricsSnapshot
    run_b: RunMetricsSnapshot
    deltas: Dict[str, Optional[float]]
