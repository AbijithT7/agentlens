# AgentLens Database & Storage Demonstration Guide (`DB_DEMO_GUIDE.md`)

**Worklet ID:** 26LAI18VITC  
**Module Folder:** `src/storage/` & `database/`  
**Database File:** `database/agentlens.db`

---

## 1. What Is DuckDB and Why Do We Use It?

- **What DuckDB is:** DuckDB is a lightweight, embedded analytical SQL database (`pip install duckdb`). Like SQLite, it runs inside your Python script using a single file (`agentlens.db`) with **no server setup** needed.
- **Why we use it:** Unlike row-oriented databases, DuckDB stores data in **columns**. When our evaluation queries only need `scenario`, `model_name`, `predicted_score`, and `simulated_latency_ms`, DuckDB reads just those columns fast—making `GROUP BY`, `AVG`, and `COUNT` queries very clean and quick.

---

## 2. What Data Do We Import?

We import **two completely separate datasets** into two separate tables inside `agentlens.db`:

1. **`samsung_traces` (`15` rows)** — Imported from `data/traces/samsung_traces.json`.
   - These are **recorded mock ReAct execution traces** from 4 Samsung customer-support scenarios (`SAM-001` success, `SAM-002` retry then succeed, `SAM-003` invalid parameters, `SAM-004` timeout).
2. **`samsung_eval` (`500` rows)** — Imported from `data/synthetic/samsung_eval_dataset.csv`.
   - These are **synthetic evaluation records** (`100` shared Samsung customer queries × `5` simulated model configurations, `seed = 42`).
   - Note: `timeout` and `invalid_params` rows (`90` out of `500`) have `retrieval_succeeded = False` and `NULL` (`NaN`) `predicted_score` so failed tool calls are never counted as retrieved documents.

---

## 3. How JSON, CSV, SQL Queries, and Parquet Work

1. **JSON & CSV Ingestion (`database_setup.py`):**
   - `load_samsung_traces()` reads `samsung_traces.json` with Python's `json` module and flattens nested `attributes` (`tool.name`, `tool.attempt`, `llm.model`) into a flat Pandas DataFrame.
   - `load_evaluation_csv()` reads `samsung_eval_dataset.csv` with `pandas.read_csv()`, safely converting numeric columns (`errors="coerce"`) so missing `predicted_score` values become clean `NULL`s in SQL instead of crashing.
   - `create_database()` connects to `agentlens.db`, writes both DataFrames into `samsung_traces` and `samsung_eval`, and prints the verified table counts.
2. **SQL Analytical Queries (`database_queries.py`):**
   - Connects to `database/agentlens.db` in `read_only=True` mode and runs 6 SQL queries (`q1`–`q6`), saving every result as a `.csv` inside `outputs/results/`.
3. **Parquet Export (`parquet_export.py`):**
   - **Why Parquet is used:** Apache Parquet is a compressed, open columnar file format. Exporting DuckDB tables to `.parquet` (`samsung_traces.parquet` is `5.15 KB`, `samsung_eval.parquet` is `16.72 KB`) makes the data portable across Python, Pandas, PyArrow, Spark, or future distributed warehouses without locking it inside one database file.
   - `export_and_verify_parquet()` exports both tables with DuckDB `COPY ... (FORMAT PARQUET)`, reads them back using `pandas.read_parquet(..., engine="pyarrow")`, verifies row counts (`15` and `500`), and prints 3 sample rows from each file.

---

## 4. What Each Python Function Does

| File | Function | Simple Purpose |
|---|---|---|
| `database_setup.py` | `verify_collector_config()` | Reads `otel-collector.yaml` and checks ports `4317`/`4318`, `memory_limiter`, `batch`, and `file` exporter. |
| `database_setup.py` | `load_samsung_traces()` | Reads `samsung_traces.json` and flattens span attributes into a Pandas table. |
| `database_setup.py` | `load_evaluation_csv()` | Reads `samsung_eval_dataset.csv` and safely handles missing (`NULL`) scores. |
| `database_setup.py` | `create_database()` | Creates `agentlens.db`, creates `samsung_traces` & `samsung_eval`, and verifies row counts. |
| `database_queries.py` | `run_all_queries()` | Runs the 6 SQL queries on `agentlens.db` and writes `q1_*.csv` through `q6_*.csv` into `results/`. |
| `parquet_export.py` | `export_and_verify_parquet()` | Exports both tables to Parquet, reads them back via PyArrow, checks counts, and prints sample rows. |
| `generate_db_diagram.py` | `generate_diagram()` | Draws `diagrams/database_architecture.png` showing DuckDB/Parquet working separately from the planned OTel Collector connection. |

---

## 5. Actual SQL Query & Explanation

Here is Query 5 (`q5_model_wise_evaluation`) from `database_queries.py`, which computes classification accuracy at threshold `0.60`:

```sql
SELECT model_name,
       COUNT(*) AS total_records,
       SUM(CASE WHEN retrieval_succeeded THEN 1 ELSE 0 END) AS valid_retrievals,
       SUM(CASE WHEN retrieval_succeeded AND predicted_score >= 0.60 AND ground_truth_relevant = 1 THEN 1 ELSE 0 END) AS tp,
       SUM(CASE WHEN retrieval_succeeded AND predicted_score < 0.60 AND ground_truth_relevant = 0 THEN 1 ELSE 0 END) AS tn,
       ROUND(
           SUM(CASE WHEN retrieval_succeeded AND ((predicted_score >= 0.60 AND ground_truth_relevant = 1)
                                             OR (predicted_score < 0.60 AND ground_truth_relevant = 0))
                    THEN 1 ELSE 0 END)::DOUBLE
           / NULLIF(SUM(CASE WHEN retrieval_succeeded THEN 1 ELSE 0 END), 0),
           4
       ) AS accuracy_at_0_60
FROM samsung_eval
GROUP BY model_name
ORDER BY accuracy_at_0_60 DESC;
```

**Line-by-line explanation:**
- `FROM samsung_eval` + `GROUP BY model_name`: Groups the `500` records into the `5` simulated model configurations (`100` rows each).
- `retrieval_succeeded`: Excludes the `18` timeout/invalid-parameter rows per model so only the `82` valid retrievals are scored.
- `predicted_score >= 0.60`: Applies the `60%` confidence threshold (`>= 0.60` means predicted relevant).
- `NULLIF(..., 0)`: Protects against division by zero if a subset ever has `0` valid rows.

---

## 6. Exact PowerShell Commands to Run Tomorrow

Open PowerShell in `C:\Users\abijith\Desktop\samsung prism\AgentLens_Abijith_Module` and run:

```powershell
$PY = "C:\Users\abijith\AppData\Local\Python\bin\python.exe"

# Step 1: Verify Collector YAML and create database/agentlens.db
& $PY -m src.storage.database_setup

# Step 2: Run all 6 analytical SQL queries and save CSVs to outputs/results/
& $PY -m database.queries.database_queries

# Step 3: Export to database/parquet/, read back, verify counts, and print sample rows
& $PY -m src.storage.parquet_export

# Step 4: Run verification tests
& $PY -m pytest tests/test_database_module.py -v
```

### Expected Outputs
- **Step 1:** Prints Collector YAML (`grpc_endpoint: 0.0.0.0:4317`, `http_endpoint: 0.0.0.0:4318`), creates `database\agentlens.db`, and prints:
  - `samsung_traces: 15 records`
  - `samsung_eval: 500 records`
- **Step 2:** Prints 6 query tables and writes `q1_total_recorded_spans.csv` through `q6_avg_relevance_by_config.csv` into `outputs\results\`.
- **Step 3:** Exports `samsung_traces.parquet` (`15 rows`, `5.15 KB`) and `samsung_eval.parquet` (`500 rows`, `16.72 KB`) into `database\parquet\`, reads both back, and prints 3 sample rows from each.
- **Step 4:** All verification tests pass (`PASSED`).
