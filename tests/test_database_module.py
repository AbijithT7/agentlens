"""Verification tests for `database_module/` (TASK 8)."""

from __future__ import annotations

from pathlib import Path
import duckdb
import pandas as pd

from database.queries.database_queries import run_all_queries
from src.storage.database_setup import create_database, verify_collector_config
from src.storage.parquet_export import export_and_verify_parquet


ROOT_DIR = Path(__file__).resolve().parents[1]


def test_collector_yaml_verified() -> None:
    info = verify_collector_config()
    assert info["grpc_endpoint"] == "0.0.0.0:4317"
    assert info["http_endpoint"] == "0.0.0.0:4318"
    assert "memory_limiter" in info and info["memory_limiter"]["limit_mib"] == 512
    assert "batch_processor" in info and info["batch_processor"]["send_batch_size"] == 1024
    assert "file" in info["exporters"]


def test_database_creation_and_exact_counts() -> None:
    db_info = create_database()
    assert Path(db_info["database_path"]).exists()
    assert set(db_info["tables"]) == {"samsung_traces", "samsung_eval"}
    assert db_info["record_counts"]["samsung_traces"] == 15
    assert db_info["record_counts"]["samsung_eval"] == 500


def test_six_sql_queries_and_null_handling() -> None:
    outputs = run_all_queries()
    assert len(outputs) == 6
    assert int(outputs["q1_total_recorded_spans"]["total_recorded_spans"].iloc[0]) == 15
    assert int(outputs["q2_spans_by_trace"]["span_count"].sum()) == 15
    assert len(outputs["q3_avg_latency_by_scenario"]) == 4
    assert len(outputs["q5_model_wise_evaluation"]) == 5
    # Verify null scores on failure rows are cleanly counted and never crash AVG()
    q6 = outputs["q6_avg_relevance_by_config"]
    assert (q6["scored_records"] == 82).all()
    assert (q6["null_score_failures"] == 18).all()

    for q_name in outputs:
        assert (ROOT_DIR / "outputs" / "results" / f"{q_name}.csv").exists()


def test_parquet_export_and_readback() -> None:
    res = export_and_verify_parquet()
    assert res["traces_count"] == 15
    assert res["eval_count"] == 500
    assert Path(res["traces_parquet"]).exists()
    assert Path(res["eval_parquet"]).exists()
    assert (ROOT_DIR / "docs" / "architecture" / "diagrams" / "database_architecture.png").exists()
