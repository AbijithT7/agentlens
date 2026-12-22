"""Collector-to-DuckDB & Parquet storage script for AgentLens.

Reuses the OpenTelemetry Collector configuration (`collector/otel-collector.yaml`)
and `agentlens_data/ingest.py` patterns to load JSON traces and CSV evaluation data.
"""

from __future__ import annotations

import json
from pathlib import Path
import duckdb
import pandas as pd
import yaml


BASE_DIR = Path(__file__).resolve().parents[2]
COLLECTOR_YAML = BASE_DIR / "config" / "otel" / "otel-collector.yaml"
TRACES_JSON = BASE_DIR / "data" / "traces" / "samsung_traces.json"
EVAL_CSV = BASE_DIR / "data" / "synthetic" / "samsung_eval_dataset.csv"
DB_DIR = BASE_DIR / "database"
PARQUET_DIR = BASE_DIR / "database" / "parquet"
RESULTS_DIR = BASE_DIR / "outputs" / "results"


def run_storage_pipeline() -> dict:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Inspect OTel Collector YAML configuration
    collector_cfg = yaml.safe_load(COLLECTOR_YAML.read_text(encoding="utf-8"))

    # 2. Load recorded mock ReAct spans (`samsung_traces.json`)
    raw_spans = json.loads(TRACES_JSON.read_text(encoding="utf-8"))
    flat_spans = []
    for sp in raw_spans:
        attrs = sp.get("attributes", {})
        flat_spans.append(
            {
                "trace_id": sp["trace_id"],
                "span_id": sp["span_id"],
                "parent_span_id": sp.get("parent_span_id"),
                "query_id": sp.get("query_id"),
                "scenario": sp.get("scenario"),
                "kind": sp["kind"],
                "name": sp["name"],
                "duration_ms": float(sp["duration_ms"]),
                "status": sp["status"],
                "tool_name": attrs.get("tool.name"),
                "tool_attempt": attrs.get("tool.attempt"),
                "error_type": sp.get("error_type"),
                "error_message": sp.get("error_message"),
                "data_origin": sp.get("data_origin", "recorded_mock_react_trace"),
            }
        )
    spans_df = pd.DataFrame(flat_spans)

    # 3. Load synthetic evaluation dataset (`samsung_eval_dataset.csv`)
    eval_df = pd.read_csv(EVAL_CSV)

    # 4. Store in DuckDB and export to Parquet
    duckdb_path = DB_DIR / "agentlens.db"
    spans_pq = PARQUET_DIR / "samsung_traces.parquet"
    eval_pq = PARQUET_DIR / "samsung_eval.parquet"
    DB_DIR.mkdir(parents=True, exist_ok=True)
    PARQUET_DIR.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect(str(duckdb_path))
    con.register("spans_src", spans_df)
    con.register("eval_src", eval_df)
    con.execute("CREATE OR REPLACE TABLE samsung_traces AS SELECT * FROM spans_src")
    con.execute("CREATE OR REPLACE TABLE samsung_eval AS SELECT * FROM eval_src")
    con.execute(f"COPY samsung_traces TO '{spans_pq.as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY samsung_eval TO '{eval_pq.as_posix()}' (FORMAT PARQUET)")

    # 5. Run clean analytical SQL queries
    q_react = con.execute(
        """
        SELECT query_id, scenario,
               COUNT(*) AS span_count,
               ROUND(MAX(CASE WHEN parent_span_id IS NULL THEN duration_ms END), 3) AS measured_root_ms,
               SUM(CASE WHEN status = 'ERROR' THEN 1 ELSE 0 END) AS error_spans
        FROM samsung_traces
        GROUP BY query_id, scenario
        ORDER BY query_id
        """
    ).fetchdf()

    q_eval = con.execute(
        """
        SELECT model_name, model_id,
               COUNT(*) AS total_records,
               SUM(CASE WHEN retrieval_succeeded THEN 1 ELSE 0 END) AS valid_retrievals,
               ROUND(AVG(simulated_latency_ms), 2) AS avg_sim_latency_ms
        FROM samsung_eval
        GROUP BY model_name, model_id
        ORDER BY model_name
        """
    ).fetchdf()

    q_parquet = con.execute(
        f"""
        SELECT scenario, COUNT(*) AS records,
               ROUND(AVG(simulated_latency_ms), 2) AS avg_sim_latency_ms
        FROM read_parquet('{eval_pq.as_posix()}')
        GROUP BY scenario
        ORDER BY avg_sim_latency_ms
        """
    ).fetchdf()
    con.close()

    report_lines = [
        "=== OTel Collector Config Summary ===",
        f"Receivers: {list(collector_cfg['receivers']['otlp']['protocols'].keys())}",
        f"Processors: {list(collector_cfg['processors'].keys())}",
        f"Exporters: {list(collector_cfg['exporters'].keys())}",
        "",
        "=== Query 1: Recorded Mock ReAct Traces (from DuckDB react_spans) ===",
        q_react.to_string(index=False),
        "",
        "=== Query 2: Synthetic Evaluation Summary by Model (from DuckDB eval_records) ===",
        q_eval.to_string(index=False),
        "",
        "=== Query 3: Scenario Latency Directly from Parquet (read_parquet) ===",
        q_parquet.to_string(index=False),
    ]
    out_txt = RESULTS_DIR / "duckdb_queries_output.txt"
    out_txt.write_text("\n".join(report_lines), encoding="utf-8")
    print("\n".join(report_lines))

    return {
        "duckdb_path": str(duckdb_path),
        "spans_parquet": str(spans_pq),
        "eval_parquet": str(eval_pq),
        "react_spans": len(spans_df),
        "eval_records": len(eval_df),
        "query_output": str(out_txt),
    }


if __name__ == "__main__":
    run_storage_pipeline()
