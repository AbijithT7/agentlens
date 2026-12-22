# AgentLens — Observability & Evaluation Toolkit for Multimodal Agentic Pipelines

**Worklet ID:** `26LAI18VITC`  
**Institution:** Vellore Institute of Technology (VIT), Chennai  
**Program:** Samsung PRISM

---

## 1. What Is AgentLens?

AgentLens is an OpenTelemetry-compatible observability, telemetry storage, and evaluation toolkit for multi-step AI agent pipelines. It captures structured parent-child execution traces (LLM reasoning steps, tool calls, retries, errors, and latencies), stores datasets and traces inside DuckDB and Apache Parquet, evaluates retrieval and reliability metrics at a `0.60` confidence threshold, and surfaces trace waterfalls via a prototype dashboard.

---

## 2. Project Architecture

```text
Agent Application (Mock Samsung Support ReAct)
        │
        ▼
AgentLens SDK (@trace_llm, @trace_tool, AgentLensCallbackHandler)
        │
        ▼
OpenTelemetry Spans (trace_id, span_id, parent_span_id, agentlens.*)
        │
        ▼
OpenTelemetry Collector YAML (OTLP gRPC :4317 / HTTP :4318)
        │   [Pending: Live Collector -> DuckDB streaming]
        ▼
DuckDB (database/agentlens.db) + Parquet (database/parquet/)
        │
        ▼
Evaluation Engine (ROC-AUC, PR-AP, Accuracy @ 0.60, Avg/P50/P95, Reliability, Synth Cost)
        │
        ▼
Dashboard Prototype UI (SQLite/Flask trace explorer & waterfall; DuckDB wiring pending)
```

---

## 3. Folder Structure

```text
AgentLens_Abijith_Module/
├── README.md                  # Project overview and runbook
├── requirements.txt           # Consolidated Python dependencies
├── pyproject.toml             # SDK & pytest configuration
│
├── config/
│   └── otel/
│       └── otel-collector.yaml
│
├── src/
│   ├── sdk/                   # OpenTelemetry SDK decorators, schema, redaction & demo pipelines
│   ├── pipelines/
│   │   ├── react/             # Implemented mock ReAct pipeline & Samsung device tool wrapper
│   │   ├── rag_tool/          # Reference RAG + tool pipeline (planned Samsung integration)
│   │   └── multimodal/        # Planned ASR / Vision / TTS pipeline scope
│   ├── collector/             # Collector YAML verification loader
│   ├── storage/               # DuckDB setup, Parquet export/read-back & collector ingest
│   ├── evaluation/            # Synthetic data generators, ROC/PR/Accuracy & extended metrics
│   └── dashboard/             # Working prototype Flask backend, frontend UI & SQLite trace DB
│
├── data/
│   ├── synthetic/             # 500 synthetic evaluation records (CSV/JSON, seed=42) & model list
│   ├── traces/                # 15 recorded mock ReAct spans & Samsung query/device catalog
│   └── samples/               # Legacy sample trace JSON
│
├── database/
│   ├── agentlens.db           # Primary DuckDB database (`samsung_traces`=15, `samsung_eval`=500)
│   ├── parquet/               # Verified Parquet exports (`samsung_traces.parquet`, `samsung_eval.parquet`)
│   └── queries/               # Analytical SQL queries script (`database_queries.py`)
│
├── outputs/
│   ├── graphs/                # Final high-res PNG evaluation graphs (1..6)
│   ├── results/               # SQL query CSVs & evaluation metric CSV summaries
│   └── reports/               # Final numerical & source audit report (`final_metrics_audit.md`)
│
├── docs/
│   ├── architecture/          # Trace schema doc & architecture block diagrams
│   ├── database/              # DuckDB demonstration & storage design docs
│   └── guides/                # Presentation guide & technical Q&A
│
├── presentation/
│   ├── AgentLens_Samsung_Final.pptx       # Combined 16-slide final presentation
│   ├── AgentLens_Samsung_Final_Polished_ContactSheet.png  # 4×4 rendered slide contact sheet
│   ├── AgentLens_Samsung_Final_Polished_Report.md         # Formatting & polish verification report
│   ├── new ppt.pptx                       # Original teammate presentation (backup)
│   └── assets/                            # Samsung PRISM PPTX template & HD graph assets
│
├── tests/                     # Unified pytest suite (SDK, pipelines, DB, Parquet, eval, PPTX)
└── archive/                   # Local-only (gitignored) historical audits, legacy data & old PPTXs
```

---

## 4. Installation (Windows PowerShell)

```powershell
python -m pip install -r requirements.txt
```

*(Python `>= 3.10` recommended; verified on Python `3.14.0`.)*

---

## 5. How to Generate Synthetic Data (Optional — Pre-Generated With `seed = 42`)

```powershell
# Re-generate 500 synthetic evaluation records (100 shared Samsung queries x 5 simulated configs)
python -m src.evaluation.generate_samsung_eval_dataset --out-dir data/synthetic --seed 42

# Re-record the 4 mock Samsung ReAct execution traces (15 spans)
python -m src.evaluation.generate_samsung_traces
```

> **Note:** Relevance scores and simulated latencies use synthetic distributions (`seed = 42`). Model names represent simulated evaluation labels, not live LLM API inference.

---

## 6. How to Run the ReAct Prototype

```powershell
python -c "from src.pipelines.react.react_agent import run_react_pipeline; print(run_react_pipeline('Check booking BK101.'))"
```

---

## 7. How to Run Database Ingestion (`agentlens.db`)

Verify Collector YAML and import `data/traces/samsung_traces.json` (`15` spans) and `data/synthetic/samsung_eval_dataset.csv` (`500` rows) into `database/agentlens.db`:

```powershell
python -m src.collector.collector_config
python -m src.storage.database_setup
```

---

## 8. How to Execute Analytical SQL Queries

Runs 6 DuckDB SQL queries (`q1`..`q6`, separating simulated latency from measured mock latency and evaluating Accuracy at `0.60` while excluding `NULL` retrieval failures):

```powershell
python -m database.queries.database_queries
```

---

## 9. How to Export & Verify Parquet

Exports `samsung_traces` and `samsung_eval` to `database/parquet/` and verifies lossless PyArrow read-back:

```powershell
python -m src.storage.parquet_export
```

---

## 10. How to Run the Evaluation Engine & Tests

```powershell
# Core evaluation metrics (ROC-AUC, PR-AP, Accuracy @ 0.60, Scenario Latency) + Graphs 1-4
python -m src.evaluation.evaluate_samsung

# Extended metrics (Avg/P50/P95 Latency, Reliability, Synthetic Tokens & Estimated Cost) + Graphs 5-6
python -m src.evaluation.evaluate_extended

# Run full automated test suite
python -m pytest tests/ -v
```

*(To launch the prototype Dashboard UI separately: `python -m src.dashboard.backend.app`)*

---

## 11. Where Graphs and Results Are Stored

- **Evaluation Graphs (PNG):** `outputs/graphs/` (`1_roc_curve_auc.png` through `6_synthetic_token_cost.png`)
- **CSV Metrics & SQL Outputs:** `outputs/results/` (`evaluation_summary.csv`, `retrieval_classification.csv`, `latency_summary.csv`, `extended_performance_reliability.csv`, `synthetic_token_cost_*.csv`, `q1..q6*.csv`)
- **Audit Report:** `outputs/reports/final_metrics_audit.md`
- **Architecture Diagrams:** `docs/architecture/diagrams/`

---

## 12. Current Implementation Status

- **Implemented Standalone Modules:** AgentLens OTel SDK & decorators, LangChain ReAct offline mock prototype (`DeterministicMockChatModel` + `lookup_samsung_device`), reproducible synthetic data generator (`seed = 42`), OpenTelemetry Collector YAML (`:4317/:4318`), DuckDB (`database/agentlens.db`), SQL analytical queries, Parquet export/read-back verification, core + extended evaluation scripts, 6 verification graphs, and the SQLite/Flask Dashboard UI prototype.
- **Pending Future Integration:** Live OTel Collector → DuckDB streaming ingestion, Dashboard UI ↔ DuckDB live evaluation wiring, concurrent load throughput benchmarking, and live API / Samsung RAG+Tool & Multimodal pipeline execution.
