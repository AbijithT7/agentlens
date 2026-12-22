# AgentLens

Observability and evaluation toolkit for multi-step AI agent pipelines.  
**Worklet ID:** `26LAI18VITC` · **Samsung PRISM** · **VIT Chennai**

> **Status:** Individual modules are built and tested separately. End-to-end integration (live Collector → DuckDB streaming, Dashboard ↔ DuckDB wiring, and live LLM inference) has not been completed yet.

---

## Standalone Modules Completed

| Module | Location | What It Does |
|---|---|---|
| **AgentLens SDK** | `src/sdk/` | OpenTelemetry-compatible decorators (`@trace_llm`, `@trace_tool`), span schema, redaction, pricing helpers, and exporters (console, OTLP, SQLite). |
| **ReAct Agent Prototype** | `src/pipelines/react/` | Offline mock ReAct pipeline using `DeterministicMockChatModel` and a `lookup_samsung_device` tool wrapper with LangChain callback instrumentation. *(RAG+Tool reference in `src/pipelines/rag_tool/`; multimodal planned.)* |
| **Synthetic Data Generators** | `src/evaluation/` | Reproducible generator (`seed=42`) producing 500 synthetic evaluation records (100 queries × 5 simulated configs) and 4 mock ReAct traces (15 spans). |
| **OTel Collector Config** | `config/otel/`, `src/collector/` | OpenTelemetry Collector YAML (`:4317` gRPC / `:4318` HTTP) and config verification loader. |
| **DuckDB & Parquet Storage** | `src/storage/`, `database/` | Ingests traces (`15` rows) and evaluation data (`500` rows) into `database/agentlens.db`, exports to `database/parquet/`, and verifies PyArrow read-back. |
| **SQL Analytical Queries** | `database/queries/` | 6 DuckDB queries (`q1`–`q6`) covering span counts, trace breakdowns, scenario latency, failure counts, and model accuracy at `0.60`. |
| **Evaluation & Graphs** | `src/evaluation/`, `outputs/` | Computes ROC-AUC, PR-AP, Accuracy @ `0.60`, Avg/P50/P95 latency, reliability, and synthetic token/cost summaries; outputs CSVs and 6 PNG graphs. |
| **Dashboard Prototype** | `src/dashboard/` | Standalone Flask + HTML/CSS/JS trace explorer and waterfall UI backed by its own local SQLite DB (`agentlens_traces.db`). |

---

## Folder Structure

```text
AgentLens/
├── config/otel/         # OpenTelemetry Collector YAML
├── src/
│   ├── sdk/             # OTel tracing SDK, decorators & exporters
│   ├── pipelines/       # Mock ReAct pipeline & reference RAG+Tool code
│   ├── collector/       # Collector YAML loader
│   ├── storage/         # DuckDB setup & Parquet export/verify
│   ├── evaluation/      # Synthetic data generators, metrics & diagrams
│   └── dashboard/       # Standalone Flask/SQLite prototype UI
├── data/                # Pre-generated synthetic dataset & recorded traces
├── database/            # DuckDB DB, Parquet exports & SQL query script
├── outputs/             # Generated graphs, CSV results & audit report
├── docs/                # Architecture diagrams, schema docs & guides
├── presentation/        # Slide decks & HD graph assets
└── tests/               # Pytest suite (27 tests)
```

---

## Setup & Usage (Windows PowerShell)

```powershell
python -m pip install -r requirements.txt
```

Run individual modules separately:

```powershell
# ReAct mock prototype
python -c "from src.pipelines.react.react_agent import run_react_pipeline; print(run_react_pipeline('Check booking BK101.'))"

# Collector config check & DuckDB setup
python -m src.collector.collector_config
python -m src.storage.database_setup

# Analytical SQL queries & Parquet export
python -m database.queries.database_queries
python -m src.storage.parquet_export

# Evaluation metrics & graphs
python -m src.evaluation.evaluate_samsung
python -m src.evaluation.evaluate_extended

# Standalone dashboard prototype (SQLite)
python -m src.dashboard.backend.app

# Test suite
python -m pytest tests/ -v
```
