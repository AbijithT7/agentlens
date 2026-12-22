"""Export `samsung_traces` and `samsung_eval` tables to Parquet, read back, and verify."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import duckdb
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "database" / "agentlens.db"
DEFAULT_RESULTS_DIR = PROJECT_ROOT / "database" / "parquet"


def export_and_verify_parquet(
    db_path: Path = DEFAULT_DB_PATH,
    results_dir: Path = DEFAULT_RESULTS_DIR,
) -> Dict[str, Any]:
    """Export DuckDB tables to Parquet, read back with Pandas/PyArrow, and verify counts."""
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB file not found: {db_path}. Run database_setup.py first.")

    results_dir.mkdir(parents=True, exist_ok=True)
    traces_pq = results_dir / "samsung_traces.parquet"
    eval_pq = results_dir / "samsung_eval.parquet"

    con = duckdb.connect(str(db_path), read_only=True)
    db_traces_count = int(con.execute("SELECT COUNT(*) FROM samsung_traces").fetchone()[0])
    db_eval_count = int(con.execute("SELECT COUNT(*) FROM samsung_eval").fetchone()[0])

    con.execute(f"COPY samsung_traces TO '{traces_pq.as_posix()}' (FORMAT PARQUET)")
    con.execute(f"COPY samsung_eval TO '{eval_pq.as_posix()}' (FORMAT PARQUET)")
    con.close()

    # Read both Parquet files back using Pandas + PyArrow
    traces_read = pd.read_parquet(traces_pq, engine="pyarrow")
    eval_read = pd.read_parquet(eval_pq, engine="pyarrow")

    assert len(traces_read) == db_traces_count, "Trace Parquet row count mismatch!"
    assert len(eval_read) == db_eval_count, "Eval Parquet row count mismatch!"

    print("=== Parquet Export & Read-Back Verification ===")
    print(
        f"1. {traces_pq.name}: {len(traces_read)} rows "
        f"(matches DuckDB={db_traces_count}), size={traces_pq.stat().st_size / 1024:.2f} KB"
    )
    print(
        f"2. {eval_pq.name}: {len(eval_read)} rows "
        f"(matches DuckDB={db_eval_count}), size={eval_pq.stat().st_size / 1024:.2f} KB"
    )

    print("\n--- Sample Records: samsung_traces.parquet (first 3 spans) ---")
    print(traces_read[["trace_id", "span_id", "query_id", "scenario", "kind", "name", "duration_ms", "status"]].head(3).to_string(index=False))

    print("\n--- Sample Records: samsung_eval.parquet (first 3 rows) ---")
    print(eval_read[["sample_id", "model_name", "scenario", "retrieval_succeeded", "ground_truth_relevant", "predicted_score", "simulated_latency_ms"]].head(3).to_string(index=False))

    return {
        "traces_parquet": str(traces_pq),
        "eval_parquet": str(eval_pq),
        "traces_count": len(traces_read),
        "eval_count": len(eval_read),
    }


if __name__ == "__main__":
    export_and_verify_parquet()
