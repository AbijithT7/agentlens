"""Verification tests for AgentLens_Review2 deliverables (0.60 threshold & final PPTX)."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd
from pptx import Presentation
import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_required_imports_work() -> None:
    import duckdb  # noqa: F401
    import flask  # noqa: F401
    import langchain_core  # noqa: F401
    import matplotlib  # noqa: F401
    import opentelemetry  # noqa: F401
    import pandas  # noqa: F401
    import pptx  # noqa: F401
    import pyarrow  # noqa: F401
    import sklearn  # noqa: F401
    import yaml  # noqa: F401


def test_csv_and_json_datasets_consistent_and_5_models_present() -> None:
    csv_df = pd.read_csv(ROOT / "data" / "synthetic" / "samsung_eval_dataset.csv")
    json_rows = json.loads((ROOT / "data" / "synthetic" / "samsung_eval_dataset.json").read_text(encoding="utf-8"))
    json_df = pd.DataFrame(json_rows)

    assert len(csv_df) == 500
    assert len(json_df) == 500
    assert csv_df["sample_id"].nunique() == 100
    assert set(csv_df["model_id"].unique()) == {
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
    }
    assert set(csv_df["scenario"].unique()) == {
        "success",
        "retry_then_succeed",
        "invalid_params",
        "timeout",
    }
    assert csv_df["record_id"].tolist() == json_df["record_id"].tolist()
    assert csv_df["ground_truth_relevant"].tolist() == json_df["ground_truth_relevant"].tolist()
    assert "predicted_relevant" in csv_df.columns

    # Timeout and invalid_params must NOT have predicted retrieval scores
    failed = csv_df[csv_df["scenario"].isin(["timeout", "invalid_params"])]
    assert (failed["retrieval_succeeded"] == False).all()  # noqa: E712
    assert failed["predicted_score"].isna().all()


def test_recorded_mock_react_traces_valid() -> None:
    traces = json.loads((ROOT / "data" / "traces" / "samsung_traces.json").read_text(encoding="utf-8"))
    assert len(traces) == 15
    assert {sp["scenario"] for sp in traces} == {
        "success",
        "retry_then_succeed",
        "invalid_params",
        "timeout",
    }
    tool_names = {sp["name"] for sp in traces if sp["kind"] == "tool"}
    assert tool_names == {"lookup_samsung_device"}


def test_duckdb_parquet_and_collector_yaml_valid() -> None:
    cfg = yaml.safe_load(
        (ROOT / "config" / "otel" / "otel-collector.yaml").read_text(encoding="utf-8")
    )
    assert "grpc" in cfg["receivers"]["otlp"]["protocols"]
    assert "http" in cfg["receivers"]["otlp"]["protocols"]

    db_path = ROOT / "database" / "agentlens.db"
    traces_pq = ROOT / "database" / "parquet" / "samsung_traces.parquet"
    eval_pq = ROOT / "database" / "parquet" / "samsung_eval.parquet"
    assert db_path.exists() and traces_pq.exists() and eval_pq.exists()

    con = duckdb.connect(str(db_path), read_only=True)
    assert con.execute("SELECT COUNT(*) FROM samsung_traces").fetchone()[0] == 15
    assert con.execute("SELECT COUNT(*) FROM samsung_eval").fetchone()[0] == 500
    assert con.execute(f"SELECT COUNT(*) FROM read_parquet('{eval_pq.as_posix()}')").fetchone()[0] == 500
    con.close()


def test_six_graphs_diagrams_metrics_060_and_final_pptx() -> None:
    graphs = sorted((ROOT / "outputs" / "graphs").glob("*.png"))
    diagrams = sorted((ROOT / "docs" / "architecture" / "diagrams").glob("*.png"))
    assert len(graphs) == 6
    assert len(diagrams) == 7  # 1, 2, 3, 4a, 4b, 5, database_architecture

    summary = pd.read_csv(ROOT / "outputs" / "results" / "evaluation_summary.csv")
    assert len(summary) == 5
    assert (summary["valid_retrieval_records"] == 82).all()
    assert (summary["excluded_failure_records"] == 18).all()
    assert (summary["threshold"] == 0.6).all()
    assert ((summary["tp"] + summary["tn"] + summary["fp"] + summary["fn"]) == 82).all()
    assert (summary["roc_auc"] > 0.75).all() and (summary["roc_auc"] < 1.0).all()

    prs_final = Presentation(str(ROOT / "presentation" / "AgentLens_Samsung_Final.pptx"))
    assert len(prs_final.slides) == 16
    for idx, slide in enumerate(prs_final.slides, start=1):
        notes = slide.notes_slide.notes_text_frame.text.strip()
        assert notes, f"Slide {idx} missing notes"
        for forbidden in ("Sumit", "Prashant", "Abijith", "Tanisi", "Review 2"):
            assert forbidden.lower() not in notes.lower(), f"Forbidden term {forbidden} in slide {idx} notes"
