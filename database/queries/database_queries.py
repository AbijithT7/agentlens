"""Run the 6 required analytical SQL queries on `agentlens.db` and export CSVs."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import duckdb
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "database" / "agentlens.db"
DEFAULT_RESULTS_DIR = PROJECT_ROOT / "outputs" / "results"


QUERIES: Dict[str, str] = {
    "q1_total_recorded_spans": """
        SELECT COUNT(*) AS total_recorded_spans
        FROM samsung_traces
    """,
    "q2_spans_by_trace": """
        SELECT trace_id,
               query_id,
               scenario,
               COUNT(*) AS span_count,
               ROUND(MAX(CASE WHEN parent_span_id IS NULL THEN duration_ms END), 3) AS measured_trace_ms
        FROM samsung_traces
        GROUP BY trace_id, query_id, scenario
        ORDER BY query_id
    """,
    "q3_avg_latency_by_scenario": """
        WITH mock_lat AS (
            SELECT scenario,
                   COUNT(*) AS mock_trace_count,
                   ROUND(AVG(duration_ms), 3) AS avg_measured_mock_ms
            FROM samsung_traces
            WHERE parent_span_id IS NULL
            GROUP BY scenario
        ),
        sim_lat AS (
            SELECT scenario,
                   COUNT(*) AS synthetic_eval_count,
                   ROUND(AVG(simulated_latency_ms), 2) AS avg_simulated_eval_ms
            FROM samsung_eval
            GROUP BY scenario
        )
        SELECT s.scenario,
               s.synthetic_eval_count,
               s.avg_simulated_eval_ms,
               m.mock_trace_count,
               m.avg_measured_mock_ms
        FROM sim_lat s
        LEFT JOIN mock_lat m ON s.scenario = m.scenario
        ORDER BY s.avg_simulated_eval_ms
    """,
    "q4_success_failure_counts": """
        SELECT 'samsung_traces (spans)' AS dataset,
               scenario,
               COUNT(*) AS total_rows,
               SUM(CASE WHEN status = 'OK' THEN 1 ELSE 0 END) AS success_count,
               SUM(CASE WHEN status != 'OK' THEN 1 ELSE 0 END) AS failure_count
        FROM samsung_traces
        GROUP BY scenario
        UNION ALL
        SELECT 'samsung_eval (records)' AS dataset,
               scenario,
               COUNT(*) AS total_rows,
               SUM(CASE WHEN retrieval_succeeded THEN 1 ELSE 0 END) AS success_count,
               SUM(CASE WHEN NOT retrieval_succeeded THEN 1 ELSE 0 END) AS failure_count
        FROM samsung_eval
        GROUP BY scenario
        ORDER BY dataset, scenario
    """,
    "q5_model_wise_evaluation": """
        SELECT model_name,
               model_id,
               COUNT(*) AS total_records,
               SUM(CASE WHEN retrieval_succeeded THEN 1 ELSE 0 END) AS valid_retrievals,
               SUM(CASE WHEN NOT retrieval_succeeded THEN 1 ELSE 0 END) AS excluded_failures,
               SUM(CASE WHEN retrieval_succeeded AND predicted_score >= 0.60 AND ground_truth_relevant = 1 THEN 1 ELSE 0 END) AS tp,
               SUM(CASE WHEN retrieval_succeeded AND predicted_score < 0.60 AND ground_truth_relevant = 0 THEN 1 ELSE 0 END) AS tn,
               SUM(CASE WHEN retrieval_succeeded AND predicted_score >= 0.60 AND ground_truth_relevant = 0 THEN 1 ELSE 0 END) AS fp,
               SUM(CASE WHEN retrieval_succeeded AND predicted_score < 0.60 AND ground_truth_relevant = 1 THEN 1 ELSE 0 END) AS fn,
               ROUND(
                   SUM(CASE WHEN retrieval_succeeded AND ((predicted_score >= 0.60 AND ground_truth_relevant = 1)
                                                     OR (predicted_score < 0.60 AND ground_truth_relevant = 0))
                            THEN 1 ELSE 0 END)::DOUBLE
                   / NULLIF(SUM(CASE WHEN retrieval_succeeded THEN 1 ELSE 0 END), 0),
                   4
               ) AS accuracy_at_0_60,
               ROUND(AVG(simulated_latency_ms), 2) AS avg_simulated_latency_ms
        FROM samsung_eval
        GROUP BY model_name, model_id
        ORDER BY accuracy_at_0_60 DESC, model_name
    """,
    "q6_avg_relevance_by_config": """
        SELECT model_name,
               model_id,
               COUNT(predicted_score) AS scored_records,
               COUNT(*) - COUNT(predicted_score) AS null_score_failures,
               ROUND(AVG(predicted_score), 4) AS avg_predicted_relevance_score,
               ROUND(AVG(CASE WHEN retrieval_succeeded THEN ground_truth_relevant::DOUBLE END), 4) AS ground_truth_relevant_rate
        FROM samsung_eval
        WHERE predicted_score IS NOT NULL OR NOT retrieval_succeeded
        GROUP BY model_name, model_id
        ORDER BY avg_predicted_relevance_score DESC
    """,
}


def run_all_queries(
    db_path: Path = DEFAULT_DB_PATH,
    results_dir: Path = DEFAULT_RESULTS_DIR,
) -> Dict[str, pd.DataFrame]:
    """Execute all 6 SQL queries on `agentlens.db` and export results as CSV."""
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB file not found: {db_path}. Run database_setup.py first.")

    results_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    outputs: Dict[str, pd.DataFrame] = {}

    try:
        for name, sql in QUERIES.items():
            df = con.execute(sql).fetchdf()
            csv_file = results_dir / f"{name}.csv"
            df.to_csv(csv_file, index=False)
            outputs[name] = df
            print(f"\n=== {name} -> {csv_file.name} ({len(df)} rows) ===")
            print(df.to_string(index=False))
    finally:
        con.close()

    return outputs


if __name__ == "__main__":
    run_all_queries()
