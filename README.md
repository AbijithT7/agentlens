# AgentLens

Observability and evaluation toolkit for multi-step AI agent pipelines.  
**Worklet ID:** `26LAI18VITC` · **Samsung PRISM** · **VIT Chennai**

---

## 1. Project Overview
AgentLens instruments multi-step LLM pipelines (ReAct, RAG + Tool, and planned multimodal workflows) with OpenTelemetry-compatible spans, persists trace telemetry in DuckDB (with Parquet export), evaluates retrieval quality, latency, reliability, and cost, and visualizes traces in a FastAPI + React dashboard.

## 2. Problem Statement
Standard application logs capture flat text messages rather than nested LLM calls, tool executions, retries, retrieval relevance scores, token consumption, or failure points across multi-step agent runs. AgentLens solves this by capturing structured parent-child OpenTelemetry spans and providing analytical SQL queries, evaluation metrics, and interactive trace inspection.

## 3. AgentLens Architecture

```text
React + Vite Frontend (src/dashboard/frontend-react/)  [:5173]
        │  REST / JSON (/api/* proxy)
        ▼
FastAPI Backend (src/dashboard/backend/fastapi_app.py)  [:8000]
        ├──► DuckDB Live Traces (database/agentlens_traces.duckdb via DuckDBSpanExporter)
        ├──► DuckDB Benchmark DB (database/agentlens.db, read-only for /api/analytics/eval)
        └──► LangChain Pipelines (ReAct & RAG+Tool via AgentLensCallbackHandler + OTelSDKAdapter)
               ├── Offline Mock (DeterministicMockChatModel)
               ├── Google Gemini (gemini-3.5-flash-lite)
               └── Groq (qwen/qwen3.8-27b)
```

*(A legacy Flask + SQLite backup prototype remains preserved at `src/dashboard/backend/app.py` and `src/dashboard/frontend/`.)*

## 4. Main Features
- **OpenTelemetry-Compatible SDK (`src/sdk/agentlens/`):** `@trace_llm`, `@trace_tool`, `@trace_retrieval`, `@trace_asr`, `@trace_tts`, `@trace_agent_step`, `run_context` / `session_context`, PII redaction + SHA-256 hashing, and `DuckDB`, `SQLite`, `Console`, and `OTLP` exporters.
- **ReAct & RAG + Tool Pipelines (`src/pipelines/`):** Offline deterministic mock execution and live Google Gemini / Groq execution with automatic span capture (`agent_step`, `llm`, `retrieval`, `tool`) and deterministic failure injection (`invalid_params`, `timeout`, `retry_then_succeed`, `irrelevant_retrieval`).
- **FastAPI + DuckDB + React Dashboard (`src/dashboard/`):** Overview stats, Runs Explorer, Trace Explorer, Trace Waterfall, Span Inspector, Custom Prompt runner (clearly distinguishing `MOCK (OFFLINE)` vs `LIVE API`), Evaluation Summary, and A/B Run Comparison.
- **Analytical DuckDB + Parquet Storage (`database/`, `src/storage/`):** Ingests benchmark datasets into DuckDB, runs 6 SQL analytical queries (`q1`–`q6`), and exports verified Parquet files.
- **Evaluation Engine (`src/evaluation/`):** Computes ROC-AUC, PR-AP, Accuracy @ `0.60`, Avg/P50/P95 latency, reliability, and synthetic token/cost estimates across 5 simulated model configurations (`seed=42`).

## 5. Technology Stack
- **Backend & SDK:** Python 3.10+, FastAPI, Uvicorn, Pydantic v2, OpenTelemetry API/SDK, LangChain Core / Google GenAI / Groq / Ollama, DuckDB, PyArrow, Pandas, scikit-learn, Matplotlib.
- **Frontend:** React 19, Vite 6.
- **Testing:** Pytest (`42` automated tests).

## 6. Repository Structure

```text
AgentLens/
├── config/otel/                  # OpenTelemetry Collector YAML (:4317 gRPC / :4318 HTTP)
├── data/
│   ├── documents/                # Local policy .txt documents for TF-IDF RAG retrieval
│   ├── synthetic/                # 500-record synthetic evaluation dataset (seed=42) & model catalog
│   └── traces/                   # 15 recorded mock ReAct spans (4 scenarios) & Samsung catalog
├── database/
│   ├── agentlens.db              # Benchmark DuckDB database (samsung_eval + samsung_traces)
│   ├── parquet/                  # Verified Parquet exports (samsung_eval & samsung_traces)
│   └── queries/                  # 6 analytical DuckDB SQL queries (q1–q6)
├── docs/
│   ├── architecture/             # Trace schema spec & 7 architecture diagrams
│   └── technical/                # Database demo guide, storage design & presentation guides
├── outputs/
│   ├── graphs/                   # 6 evaluation PNG charts (ROC, PR, Accuracy@0.60, Latency, Reliability, Cost)
│   ├── reports/                  # Numerical metrics provenance audit
│   └── results/                  # CSV outputs from evaluation scripts & SQL queries (q1–q6)
├── presentation/                 # Final 16-slide Samsung PRISM deck & HD graph assets
├── reports/                      # Project audits, FastAPI/React status, Gemini/Groq & cleanup reports
├── src/
│   ├── collector/                # OTel Collector YAML verification loader
│   ├── dashboard/                # FastAPI + DuckDB backend, React+Vite UI & legacy Flask backup
│   ├── evaluation/               # Synthetic dataset/trace generators, evaluation engine & diagram scripts
│   ├── pipelines/                # ReAct, RAG+Tool, instrumentation callback handler & model config
│   ├── sdk/                      # Core AgentLens OpenTelemetry SDK, decorators, pricing, redaction & exporters
│   └── storage/                  # DuckDB setup, Parquet export/verify & OTLP JSON ingestion CLI
├── tests/                        # Pytest suite (42 tests)
├── .env.example                  # Environment variable template (never commit .env)
├── pyproject.toml                # Package & pytest configuration
└── requirements.txt              # Python dependencies
```

## 7. Installation Instructions

```powershell
# Python dependencies
py -m pip install -r requirements.txt

# React frontend dependencies
cd src\dashboard\frontend-react
npm install
cd ..\..\..
```

## 8. Environment Configuration

Copy `.env.example` to `.env` and add your keys if running live models:

```powershell
Copy-Item .env.example .env
```

Variables in `.env` (gitignored):
- `GOOGLE_API_KEY` — required when selecting **Google Gemini** (`gemini-3.5-flash-lite`)
- `GROQ_API_KEY` — required when selecting **Groq** (`qwen/qwen3.8-27b`)
- `AGENTLENS_MODEL_NAME` *(optional)* — overrides default model name
- `OLLAMA_BASE_URL` *(optional)* — defaults to `http://localhost:11434`

Missing credentials return an explicit validation error (`HTTP 400`) rather than silently falling back to Mock.

## 9. FastAPI Startup

```powershell
py -m uvicorn src.dashboard.backend.fastapi_app:app --host 127.0.0.1 --port 8000
```
- Health check: `http://127.0.0.1:8000/api/health`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

*(Legacy Flask + SQLite backup if needed: `py src/dashboard/backend/app.py` → `http://127.0.0.1:5050`)*

## 10. React Startup

In a second terminal:
```powershell
cd src\dashboard\frontend-react
npm run dev
```
Open **`http://127.0.0.1:5173`** in your browser (Vite proxies `/api/*` requests to `http://127.0.0.1:8000`).

## 11. ReAct Execution

```powershell
# Offline deterministic mock
py -m src.pipelines.react.react_agent --provider mock --query "Check booking BK101"

# Export spans directly to SQLite/DuckDB via --export-db or live providers
py -m src.pipelines.react.react_agent --provider gemini --query "Check booking BK101"
```

## 12. RAG Execution

```powershell
# Chunked TF-IDF retrieval over data/documents/ + tool call
py -m src.pipelines.rag_tool.rag_tool_agent --provider mock --query "Can I reschedule BK101?"
```

## 13. Gemini and Groq Integration
- **Providers:** `Mock (Offline)` (`DeterministicMockChatModel`), `Google Gemini` (`gemini-3.5-flash-lite`), and `Groq` (`qwen/qwen3.8-27b`).
- **UI & API (`/api/run_custom`):** Records a new DuckDB trace per prompt and displays execution mode (`LIVE API` vs `MOCK (OFFLINE)`), provider, model identifier, trace ID, actual latency, input/output/total tokens, and estimated USD cost (`N/A` for mock runs or models without verified pricing).

## 14. Trace Inspection
- Select any run in **Runs Explorer** and any trace in **Trace Explorer** to inspect the nested **Trace Waterfall** (`agent_step`, `retrieval`, `llm`, `tool`, `asr`, `tts`) and **Span Inspector** (attributes, redacted I/O, SHA-256 hashes, latency, tokens, and cost).

## 15. DuckDB and Parquet

```powershell
# Verify OTel Collector YAML & recreate benchmark DuckDB
py -m src.collector.collector_config
py -m src.storage.database_setup

# Execute 6 SQL analytical queries (q1–q6)
py -m database.queries.database_queries

# Export DuckDB tables to Parquet & verify PyArrow read-back
py -m src.storage.parquet_export
```

- **Live trace storage:** `database/agentlens_traces.duckdb` (created and seeded on FastAPI startup).
- **Benchmark storage (read-only in dashboard):** `database/agentlens.db` (`samsung_traces`: 15 rows; `samsung_eval`: 500 rows) and `database/parquet/*.parquet`.

## 16. Evaluation Metrics
> **Important Distinction:** The 5-model evaluation benchmark (`500` records, `seed=42`, threshold `0.60`) and token/cost projections (`324,173` tokens, `$0.26413`) are **synthetic benchmarks** demonstrating the evaluation workflow. Recorded ReAct trace timings (`15` spans, `19.096 ms` avg root latency) are **offline mock executions**, while `/api/run_custom` Gemini/Groq runs record **actual live API responses, latencies, and token counts**.

```powershell
py -m src.evaluation.evaluate_samsung
py -m src.evaluation.evaluate_extended
```

## 17. Testing Instructions

```powershell
# Run full test suite (all 42 tests; live Gemini/Groq tests run when keys are set in .env)
py -m pytest tests/ -v

# Build React production bundle
cd src\dashboard\frontend-react
npm run build
```

## 18. Current Limitations and Future Work
- **OpenTelemetry Collector streaming:** `config/otel/otel-collector.yaml` (`:4317`/`:4318`) is validated as YAML, but live Collector → DuckDB streaming is not wired yet.
- **Multimodal pipeline:** `src/pipelines/multimodal/` is planned; current multimodal spans in demo runs use mock `@trace_asr` / `@trace_tts` decorators in `src/sdk/demo_pipelines.py`.
- **Advanced dashboard workflows:** Failure replay, statistical drift visualizations (`ks_drift` / `proportion_drift`), and full 5-model live API benchmarking are planned for upcoming milestones.
- **Legacy backup:** `src/dashboard/backend/app.py` (Flask + SQLite) remains in place as a fallback until final cutover.
