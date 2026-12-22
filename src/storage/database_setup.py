"""Create the AgentLens DuckDB database (`database/agentlens.db`) and inspect Collector YAML.

Imports:
1. Recorded mock ReAct traces from `data/traces/samsung_traces.json`.
2. Synthetic evaluation records from `data/synthetic/samsung_eval_dataset.csv`.

Also validates `config/otel/otel-collector.yaml` without attempting
a live Collector-to-DuckDB connection (that integration is planned).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import duckdb
import pandas as pd
import yaml


from src.collector.collector_config import DEFAULT_COLLECTOR_YAML, verify_collector_config  # noqa: F401

MODULE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = MODULE_DIR.parents[1]

DEFAULT_DB_PATH = PROJECT_ROOT / "database" / "agentlens.db"
DEFAULT_TRACES_JSON = PROJECT_ROOT / "data" / "traces" / "samsung_traces.json"
DEFAULT_EVAL_CSV = PROJECT_ROOT / "data" / "synthetic" / "samsung_eval_dataset.csv"


# `verify_collector_config` is imported from `src.collector.collector_config`


def load_samsung_traces(json_path: Path = DEFAULT_TRACES_JSON) -> pd.DataFrame:
    """Load `samsung_traces.json` into a clean flat DataFrame."""
    raw_spans: List[Dict[str, Any]] = json.loads(json_path.read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = []
    for sp in raw_spans:
        attrs = sp.get("attributes") or {}
        rows.append(
            {
                "trace_id": str(sp.get("trace_id", "")),
                "span_id": str(sp.get("span_id", "")),
                "parent_span_id": sp.get("parent_span_id"),
                "query_id": sp.get("query_id"),
                "scenario": sp.get("scenario"),
                "kind": str(sp.get("kind", "unknown")),
                "name": str(sp.get("name", "unnamed")),
                "start_time": float(sp["start_time"]) if sp.get("start_time") is not None else None,
                "end_time": float(sp["end_time"]) if sp.get("end_time") is not None else None,
                "duration_ms": float(sp["duration_ms"]) if sp.get("duration_ms") is not None else None,
                "status": str(sp.get("status", "UNSET")),
                "tool_name": attrs.get("tool.name"),
                "tool_attempt": int(attrs["tool.attempt"]) if attrs.get("tool.attempt") is not None else None,
                "llm_model": attrs.get("llm.model"),
                "error_type": sp.get("error_type"),
                "error_message": sp.get("error_message"),
                "data_origin": sp.get("data_origin", "recorded_mock_react_trace"),
            }
        )
    return pd.DataFrame(rows)


def load_evaluation_csv(csv_path: Path = DEFAULT_EVAL_CSV) -> pd.DataFrame:
    """Load `samsung_eval_dataset.csv` into a DataFrame, preserving nulls cleanly."""
    df = pd.read_csv(csv_path)
    # Ensure numeric and boolean columns have explicit clean types even with missing values
    df["retrieval_succeeded"] = df["retrieval_succeeded"].astype(bool)
    df["ground_truth_relevant"] = pd.to_numeric(df["ground_truth_relevant"], errors="coerce").fillna(0).astype(int)
    df["predicted_score"] = pd.to_numeric(df["predicted_score"], errors="coerce")
    df["predicted_relevant"] = pd.to_numeric(df["predicted_relevant"], errors="coerce").fillna(0).astype(int)
    df["simulated_latency_ms"] = pd.to_numeric(df["simulated_latency_ms"], errors="coerce")
    return df


def create_database(
    db_path: Path = DEFAULT_DB_PATH,
    traces_json: Path = DEFAULT_TRACES_JSON,
    eval_csv: Path = DEFAULT_EVAL_CSV,
) -> Dict[str, Any]:
    """Create `database/agentlens.db`, import both datasets into separate tables, and verify counts."""
    traces_df = load_samsung_traces(traces_json)
    eval_df = load_evaluation_csv(eval_csv)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))
    con.register("traces_input", traces_df)
    con.register("eval_input", eval_df)

    con.execute("CREATE TABLE samsung_traces AS SELECT * FROM traces_input")
    con.execute("CREATE TABLE samsung_eval AS SELECT * FROM eval_input")
    con.unregister("traces_input")
    con.unregister("eval_input")

    tables = [row[0] for row in con.execute("SHOW TABLES").fetchall()]
    counts = {
        tbl: int(con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        for tbl in tables
    }
    con.close()

    return {
        "database_path": str(db_path),
        "tables": tables,
        "record_counts": counts,
    }


def main() -> None:
    print("=== 1. Inspecting OpenTelemetry Collector Configuration ===")
    collector_info = verify_collector_config()
    print(json.dumps(collector_info, indent=2))

    print("\n=== 2. Creating DuckDB Database (agentlens.db) ===")
    db_info = create_database()
    print(f"Database file: {db_info['database_path']}")
    print("Tables created and verified record counts:")
    for tbl, cnt in db_info["record_counts"].items():
        print(f"  - {tbl}: {cnt} records")


if __name__ == "__main__":
    main()
