"""Core AgentLens analytical queries."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import duckdb

SQL = {
"latency": """SELECT run_id, kind, count(*) AS span_count,
 quantile_cont(latency_ms, 0.50) AS p50_latency_ms,
 quantile_cont(latency_ms, 0.95) AS p95_latency_ms
 FROM spans WHERE latency_ms IS NOT NULL GROUP BY run_id, kind ORDER BY run_id, kind""",
"cost": """SELECT run_id, round(sum(coalesce(cost_usd,0)),6) AS total_cost_usd,
 sum(coalesce(input_tokens,0)) AS input_tokens,
 sum(coalesce(output_tokens,0)) AS output_tokens
 FROM spans GROUP BY run_id ORDER BY run_id""",
"tool_chains": """SELECT run_id, trace_id,
 string_agg(kind || ':' || name || CASE WHEN error IS NOT NULL THEN '[ERROR]' ELSE '' END,
 ' -> ' ORDER BY timestamp NULLS LAST, span_id) AS operation_chain,
 count(*) AS span_count, sum(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END) AS error_count
 FROM spans GROUP BY run_id, trace_id ORDER BY run_id, trace_id""",
"run_comparison": """WITH agg AS (
 SELECT run_id, count(*) AS span_count,
 quantile_cont(latency_ms,0.50) AS p50_latency_ms,
 quantile_cont(latency_ms,0.95) AS p95_latency_ms,
 sum(coalesce(cost_usd,0)) AS total_cost_usd,
 sum(coalesce(input_tokens,0)) AS input_tokens,
 sum(coalesce(output_tokens,0)) AS output_tokens,
 sum(CASE WHEN error IS NOT NULL OR success = false THEN 1 ELSE 0 END) AS failed_spans
 FROM spans GROUP BY run_id)
 SELECT *, round(failed_spans::DOUBLE / nullif(span_count,0),4) AS error_rate
 FROM agg ORDER BY run_id"""
}

def run_query(db_path: str, query_name: str):
    con=duckdb.connect(db_path,read_only=True)
    try: return con.execute(SQL[query_name]).fetchdf()
    finally: con.close()

def export_reports(db_path: str, out_dir: str="reports"):
    out=Path(out_dir); out.mkdir(parents=True,exist_ok=True)
    for name in SQL:
        df=run_query(db_path,name)
        df.to_csv(out/f"{name}.csv",index=False)
        print(f"{name}: {len(df)} rows -> {out/f'{name}.csv'}")

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--db",default="data/agentlens.duckdb"); p.add_argument("--query",choices=list(SQL)+["all"],default="all"); p.add_argument("--out",default="reports")
    a=p.parse_args()
    if a.query=="all": export_reports(a.db,a.out)
    else: print(run_query(a.db,a.query).to_string(index=False))
