"""Generate clean, component-based block diagrams for AgentLens presentation."""

from __future__ import annotations

from pathlib import Path
from typing import List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


OUT_DIR = Path(__file__).resolve().parents[2] / "docs" / "architecture" / "diagrams"

BLUE = {"fc": "#DCE8F3", "ec": "#2F80C8"}
TEAL = {"fc": "#CCFBF1", "ec": "#0D9488"}
GRAY = {"fc": "#F1F5F9", "ec": "#64748B"}


def _setup(title: str, subtitle: str, width: float = 10.5, height: float = 4.4):
    fig, ax = plt.subplots(figsize=(width, height))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("#F8FAFC")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    ax.text(2.5, 94, title, fontsize=13.5, fontweight="bold", color="#0F172A", va="top")
    ax.text(2.5, 86.5, subtitle, fontsize=9.5, color="#475569", va="top")
    return fig, ax


def _node(ax, x: float, y: float, w: float, h: float, title: str, body: str, style: dict = BLUE) -> None:
    p = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.6,rounding_size=2.0",
        facecolor=style["fc"],
        edgecolor=style["ec"],
        linewidth=1.8,
        zorder=2,
    )
    ax.add_patch(p)
    ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center", fontsize=10.0, fontweight="bold", color="#0F172A", zorder=3)
    ax.text(x + w / 2, y + h * 0.28, body, ha="center", va="center", fontsize=8.3, color="#334155", zorder=3)


def _arrow(ax, x1: float, y1: float, x2: float, y2: float, label: str = "") -> None:
    arr = FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>,head_length=6,head_width=3.5", lw=1.8, color="#1E293B", zorder=4)
    ax.add_patch(arr)
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 3, label, ha="center", va="bottom", fontsize=8.0, color="#334155")


def _save(fig, name: str) -> str:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p = OUT_DIR / name
    fig.tight_layout()
    fig.savefig(p, dpi=220)
    plt.close(fig)
    return str(p)


def generate_diagrams() -> List[str]:
    paths: List[str] = []

    # 1. Overall AgentLens Architecture
    fig, ax = _setup(
        "AgentLens System Architecture (Modular Development Stage)",
        "Independent working modules aligned via standard OpenTelemetry spans, JSON traces, and DuckDB tables",
    )
    _node(ax, 3, 44, 19, 28, "ReAct Pipeline", "Mock LLM + Samsung\nDevice Lookup Tool", BLUE)
    _node(ax, 26, 44, 21, 28, "AgentLens SDK", "@trace_* Decorators\n& Callback Handler", BLUE)
    _node(ax, 51, 44, 22, 28, "Collector & Storage", "OTel Collector YAML\nDuckDB + Parquet", TEAL)
    _node(ax, 77, 44, 20, 28, "Eval & Dashboard", "Evaluation Engine (4 Graphs)\nDashboard Prototype", TEAL)
    _arrow(ax, 22, 58, 26, 58)
    _arrow(ax, 47, 58, 51, 58, "OTel")
    _arrow(ax, 73, 58, 77, 58, "SQL")
    _node(ax, 15, 12, 70, 18, "Planned End-to-End Integration", "Connect LangChain Callbacks -> AgentLens SDK -> Live OTel Collector -> Unified Dashboard", GRAY)
    paths.append(_save(fig, "1_overall_architecture.png"))

    # 2. ReAct Pipeline Working Diagram
    fig, ax = _setup(
        "ReAct Pipeline Workflow (Samsung Support Example)",
        'Query: "My Galaxy S25 Ultra screen cracked. Is it covered under Samsung Care+?"',
    )
    _node(ax, 2, 36, 16, 32, "1. Customer Query", "Galaxy S25 Ultra\nscreen crack question", BLUE)
    _node(ax, 22, 36, 17, 32, "2. Mock LLM", "Reasons & selects\nlookup_samsung_device", BLUE)
    _node(ax, 43, 36, 18, 32, "3. Tool Call", "SM-S938B lookup\n(Captures retry/error)", TEAL)
    _node(ax, 65, 36, 16, 32, "4. Device Info", "Care+ = YES\nWarranty = ACTIVE", BLUE)
    _node(ax, 84, 36, 14, 32, "5. Final Answer", "Covered under\nSamsung Care+", TEAL)
    _arrow(ax, 18, 52, 22, 52)
    _arrow(ax, 39, 52, 43, 52)
    _arrow(ax, 61, 52, 65, 52)
    _arrow(ax, 81, 52, 84, 52)
    paths.append(_save(fig, "2_react_pipeline.png"))

    # 3. SDK Instrumentation
    fig, ax = _setup(
        "AgentLens SDK & Callback Instrumentation",
        "Records trace_id, span_id, execution duration, status, retries, and errors",
    )
    _node(ax, 4, 38, 20, 30, "Python / LangChain Call", "@trace_llm / @trace_tool\nor CallbackHandler", BLUE)
    _node(ax, 29, 38, 21, 30, "Span Start Hook", "Assigns trace_id, span_id\n& parent_span_id", BLUE)
    _node(ax, 55, 38, 20, 30, "Execution & Timing", "Measures duration_ms\nCatches Timeout/ValueErr", TEAL)
    _node(ax, 79, 38, 17, 30, "Span Output", "JSON / SQLite\nReady for Analysis", TEAL)
    _arrow(ax, 24, 53, 29, 53)
    _arrow(ax, 50, 53, 55, 53)
    _arrow(ax, 75, 53, 79, 53)
    paths.append(_save(fig, "3_sdk_instrumentation.png"))

    # 4a. Collector Configuration Workflow (Planned Live Integration)
    fig, ax = _setup(
        "Diagram 1: OpenTelemetry Collector Configuration",
        "Receives OTLP telemetry (gRPC 4317 / HTTP 4318) with memory_limiter & batch processing",
        width=9.5,
        height=2.6,
    )
    _node(ax, 3, 22, 20, 50, "Agent Application", "Emits Agent Spans", BLUE)
    _node(ax, 28, 22, 20, 50, "OpenTelemetry SDK", "OTLP Export Protocol", BLUE)
    _node(ax, 53, 22, 21, 50, "OTel Collector", "gRPC:4317 | HTTP:4318\nLimiter + Batch", TEAL)
    _node(ax, 79, 22, 18, 50, "Future Integration", "Live Pipeline Sink\n(Pending)", GRAY)
    _arrow(ax, 23, 47, 28, 47)
    _arrow(ax, 48, 47, 53, 47)
    _arrow(ax, 74, 47, 79, 47)
    paths.append(_save(fig, "4a_collector_workflow.png"))

    # 4b. Currently Working Storage Workflow (Standalone DuckDB + Parquet)
    fig, ax = _setup(
        "Diagram 2: Currently Working Analytical Storage",
        "Standalone script loads JSON traces (15 spans) & CSV eval records (500 rows) into DuckDB & Parquet",
        width=9.5,
        height=2.6,
    )
    _node(ax, 3, 22, 23, 50, "Input Datasets", "Samsung Traces (JSON)\n+ Eval Dataset (CSV)", BLUE)
    _node(ax, 31, 22, 19, 50, "DuckDB", "react_spans (15)\neval_records (500)", TEAL)
    _node(ax, 55, 22, 19, 50, "SQL Queries", "Scenario Latency &\nModel Aggregations", BLUE)
    _node(ax, 79, 22, 18, 50, "Parquet Exports", "samsung_spans.parquet\nsamsung_eval.parquet", TEAL)
    _arrow(ax, 26, 47, 31, 47)
    _arrow(ax, 50, 47, 55, 47)
    _arrow(ax, 74, 47, 79, 47)
    paths.append(_save(fig, "4b_duckdb_storage_workflow.png"))

    # 5. Evaluation Pipeline
    fig, ax = _setup(
        "Evaluation Engine Pipeline (Threshold = 0.60)",
        "Timeouts & invalid-parameter records are excluded from relevance classification & ROC-AUC",
    )
    _node(ax, 3, 38, 20, 30, "DuckDB Input", "500 Synthetic Records\n+ 15 Mock ReAct Spans", TEAL)
    _node(ax, 27, 38, 22, 30, "Filter Valid Retrievals", "Keep success & retry (82/cfg)\nExclude timeout/invalid (18)", BLUE)
    _node(ax, 53, 38, 22, 30, "Compute 4 Metrics", "ROC-AUC, PR-AP,\nAccuracy@0.60, Latency", TEAL)
    _node(ax, 79, 38, 18, 30, "Final Outputs", "3 Summary CSVs\n& 4 Clean Graphs", TEAL)
    _arrow(ax, 23, 53, 27, 53)
    _arrow(ax, 49, 53, 53, 53)
    _arrow(ax, 75, 53, 79, 53)
    paths.append(_save(fig, "5_evaluation_pipeline.png"))

    return paths


if __name__ == "__main__":
    for p in generate_diagrams():
        print("Generated:", p)
