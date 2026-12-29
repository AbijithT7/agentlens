# AgentLens – Beginner-Friendly Presentation Guide

**Project:** AgentLens – Observability & Evaluation Toolkit for Multimodal Agentic Pipelines  
**Worklet ID:** 26LAI18VITC  
**Institution:** VIT Chennai  
**Presentation File:** `AgentLens_Review2/presentation/AgentLens_Professional_Final.pptx`

---

## 1. Four Concepts Not to Mix Up

1. **Synthetic Input Data (`samsung_dataset.json`, `samsung_eval_dataset.csv`)**: Realistic Samsung customer queries, mock device records, and 500 simulated scoring records created with `seed = 42` so we can test our evaluation pipeline without paid APIs.
2. **Recorded Mock Execution Traces (`samsung_traces.json`)**: Actual trace logs recorded when the ReAct Pipeline ran offline using `DeterministicMockChatModel` and `lookup_samsung_device()` (`15` spans across `4` scenarios).
3. **Evaluation Algorithms (`evaluate_samsung.py`)**: Python metrics (`scikit-learn` + `DuckDB`) that exclude `timeout`/`invalid_params` from retrieval classification, apply the `0.60` confidence threshold (`predicted_score >= 0.60`), and summarize latencies.
4. **Generated Graphs (`outputs/graphs/*.png`)**: The 4 PNG charts plotted directly from DuckDB and the CSV outputs.

---

## 2. Step-by-Step Walkthrough of One Samsung Query & One Eval Record

### A. One Mock ReAct Query (`SAM-001` in `samsung_traces.json`)
- **Customer Query:** `"My Galaxy S25 Ultra screen cracked. Is it covered under Samsung Care+?"`
- **Step 1 (Root Span `agent`):** LangChain starts the chain and assigns `trace_id = 100b6997...` and `span_id = c96522e0...`.
- **Step 2 (Mock LLM Span `llm`):** `DeterministicMockChatModel` reasons and selects `lookup_samsung_device(device_id="SM-S938B")`.
- **Step 3 (Tool Span `tool`):** `lookup_samsung_device("SM-S938B")` runs in `0.573 ms` (`status = "OK"`, `tool.attempt = 1`) and returns `{"product": "Galaxy S25 Ultra", "warranty_status": "ACTIVE", "samsung_care_plus": "YES..."}`.
- **Step 4 (Final Mock LLM Span `llm`):** Reads the tool response and writes the final customer reply (`measured root latency = 3.845 ms`).

### B. One Synthetic Evaluation Record (`SAM-E001` for `Gemini 3.8 Flash`)
- **Sample ID:** `SAM-E001` (shared across all 5 simulated configurations).
- **Candidate Document (`DOC-CARE-01`):** `"Samsung Care+ Accidental Screen Damage Policy"` (matches query topic, so `ground_truth_relevant = 1`).
- **Simulated Score:** `predicted_score >= 0.60` → classified as `predicted_relevant = 1` (**True Positive**).
- **Formula:** `Accuracy = (TP + TN) / (TP + TN + FP + FN)`. On `Gemini 3.8 Flash` (`n = 82` valid retrievals): `(36 + 35) / 82 = 86.59%`.

---

## 3. Slide-by-Slide Presentation Guide (15 Slides)

1. **Slide 1 — AgentLens – Project Progress Update:** Introduce Worklet `26LAI18VITC` (VIT Chennai), the four core components, and clarify that end-to-end integration is planned for the next milestone.
2. **Slide 2 — Problem Statement and AgentLens Objective:** Explain why plain logs fail for multi-step agents using the Galaxy S25 Ultra Care+ query.
3. **Slide 3 — Development Progress:** Walk through the 4 independent components (`AgentLens SDK`, `ReAct Pipeline & Callback Handler`, `Collector/Storage/Evaluation`, `Dashboard Prototype`), distinguishing working tests from pending integration.
4. **Slide 4 — System Architecture:** Explain `1_overall_architecture.png` and how components communicate via OpenTelemetry spans, JSON, and DuckDB.
5. **Slide 5 — AgentLens: Three Pipeline Workflows:** Contrast `Pipeline 1: ReAct Pipeline – CURRENT IMPLEMENTATION` (detailed 8-step flow + Galaxy S25 Ultra example + offline `DeterministicMockChatModel` label) against `Pipeline 2: RAG + Tool – PLANNED` and `Pipeline 3: Multimodal – PLANNED` (`"Planned – Future Development"`).
6. **Slide 6 — SDK Instrumentation, Code and Trace Output:** Show `3_sdk_instrumentation.png`, `lookup_samsung_device()`, and a real span from `samsung_traces.json`.
7. **Slide 7 — Synthetic Data Methodology:** Contrast Dataset 1 (`samsung_traces.json`, `15` spans) vs Dataset 2 (`samsung_eval_dataset.csv`, `500` records, `seed = 42`), emphasizing neither represents live LLM benchmarking.
8. **Slide 8 — Simulated Model Configurations:** Walk through the 5 verified free-tier configs (`Gemini 3.8 Flash`, `Gemini 3.5 Flash-Lite`, `GPT-OSS 20B`, `GPT-OSS 120B`, `Qwen 3.8 27B`), noting `"Not publicly disclosed"` for Google proprietary parameter counts.
9. **Slide 9 — Telemetry Storage and Analytical Query Engine:** Walk through Diagram 1 (Collector Configuration `4317`/`4318` → Future Integration) separately from Diagram 2 (Currently Working Storage: `JSON + CSV -> DuckDB -> SQL -> Parquet`) and show the actual `database_setup.py` / `database_queries.py` SQL query and output.
10. **Slide 10 — Evaluation Methodology:** Explain ROC-AUC, Precision, Recall, Average Precision, `0.60` threshold classification (`predicted_score >= 0.60`), and Latency in plain English.
11. **Slide 11 — Evaluation Results: ROC-AUC & Precision-Recall Curves:** Show Graph 1 (`0.806–0.938`) and Graph 2 (`0.815–0.952`), noting they sweep all thresholds (unchanged by `0.60`).
12. **Slide 12 — Evaluation Results: Relevance Accuracy @ 0.60 & Latency:** Show Graph 3 (`67.1%–86.6%` at `>= 0.60`) and Graph 4 (Simulated vs Measured Mock ReAct Latency kept strictly separate).
13. **Slide 13 — Dashboard Prototype:** Explain trace overview, parent-child tree, waterfall timeline, latency, and error inspection on SQLite (`33` spans), noting DuckDB dashboard integration is pending.
14. **Slide 14 — Potential Applications in the Samsung Ecosystem:** Discuss potential use cases across Samsung Care+, SmartThings, Galaxy AI, and Bixby (explicitly not deployed implementations).
15. **Slide 15 — Current Status and Future Development Roadmap:** Summarize all 7 working components vs 6 planned next-milestone items.
