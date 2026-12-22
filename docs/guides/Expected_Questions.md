# AgentLens – Expected Mentor Questions & Answers

**Worklet ID:** 26LAI18VITC  
**Total Questions:** 15 (Beginner-Friendly & Technically Accurate)

---

### 1. Why did you use synthetic data?
**Answer:** Using synthetic data with a fixed seed (`seed = 42`) lets us test trace ingestion, DuckDB queries, and evaluation graphs reproducibly offline without spending money on APIs or hitting rate limits before all components are wired together.

### 2. How was the synthetic data generated?
**Answer:** We maintain two separate datasets: (1) `samsung_traces.json` (`15` spans) recorded by running the mock ReAct pipeline locally on 4 Samsung support scenarios, and (2) `samsung_eval_dataset.csv` (`500` rows) created in Python from 100 shared Samsung queries × 5 simulated configurations (`seed = 42`), where ground-truth relevance comes from query-document topic match and scores come from Beta distributions.

### 3. Why did you select these five models (`Gemini 3.8 Flash`, `Gemini 3.5 Flash-Lite`, `GPT-OSS 20B`, `GPT-OSS 120B`, `Qwen 3.8 27B`)?
**Answer:** We verified from official Google AI Studio and Groq documentation that all five models are currently available and offer a free tier, making them practical candidates for live experiments in the next milestone.

### 4. Were actual models executed?
**Answer:** **No.** The ReAct trace demo uses `DeterministicMockChatModel` offline, and the 500 evaluation records use simulated scores and latencies. The five model names are simulated evaluation labels, not live LLM benchmarks.

### 5. What is ReAct?
**Answer:** ReAct stands for **Reason + Act**. Instead of guessing device status from memory, the LLM reasons about the customer's question, calls `lookup_samsung_device()`, reads the returned warranty/Care+ info, and then writes the final answer.

### 6. What is a trace and a span?
**Answer:** A **trace** (`trace_id`) represents one complete customer request from start to finish. A **span** (`span_id`) represents one step inside that request—such as an LLM call, a tool lookup, or a retry—with its own duration and status.

### 7. What is ROC-AUC?
**Answer:** ROC-AUC measures how well the system separates relevant from irrelevant documents across **all** thresholds (`0.5` = random guessing, `1.0` = perfect separation). Because it sweeps all thresholds, it does not change when we set our classification cutoff to `0.60`.

### 8. What are Precision and Recall?
**Answer:**
- **Precision:** Of all documents predicted as relevant (`score >= 0.60`), how many are actually relevant (`TP / (TP + FP)`)?
- **Recall:** Of all actually relevant documents, how many were identified (`TP / (TP + FN)`)?

### 9. How is Retrieval Accuracy calculated?
**Answer:** Using the `0.60` confidence threshold (`predicted_relevant = predicted_score >= 0.60`) and `Accuracy = (TP + TN) / (TP + TN + FP + FN)` on valid retrievals (`n = 82` per configuration). Timeout and invalid-parameter rows (`18` per config) are excluded because no document was retrieved.

### 10. How is Latency calculated?
**Answer:** We report two latencies separately: (1) **Simulated Evaluation Latency** generated per scenario (`65.48 ms` to `458.81 ms`), and (2) **Measured Mock ReAct Latency** from root spans in `samsung_traces.json` (`1.298 ms` to `52.377 ms`). We never use RNG runtime as retrieval latency.

### 11. Why DuckDB (and Parquet)?
**Answer:** DuckDB is an embedded columnar SQL database ideal for fast analytical aggregations (`AVG`, `GROUP BY`, `COUNT`) without running a separate database server. Parquet exports store those tables in efficient, portable columnar files.

### 12. What is currently working?
**Answer:** Seven components are working independently: the AgentLens SDK (`7/7` tests), Mock ReAct pipeline with Samsung tool & callbacks (`8/8` tests), OpenTelemetry Collector YAML configuration, DuckDB & Parquet storage (`15` spans, `500` eval rows), synthetic evaluation engine (`0.60` threshold), 4 evaluation graphs, and the SQLite Dashboard Prototype (`33` seeded spans).

### 13. Why is full integration pending?
**Answer:** We deliberately validated each component independently with clean interfaces first so bugs in one module do not block the others. Connecting the Callback Handler → AgentLens SDK → Live OTel Collector → DuckDB → Dashboard is our main next-milestone objective.

### 14. How does AgentLens help Samsung?
**Answer:** Potentially across Samsung Care+ assistants, SmartThings troubleshooting, Galaxy AI workflows, and Bixby voice pipelines—helping engineers spot slow tools, failed lookups, retrieval gaps, and costly steps while hashing PII before storage.

### 15. What is the next milestone?
**Answer:** Wire end-to-end telemetry (`ReAct -> SDK -> Live OTel Collector -> DuckDB`), run live free-tier Gemini/Groq API experiments, implement the planned RAG + Tool and Multimodal pipelines, and display DuckDB evaluation charts inside the Dashboard Prototype.
