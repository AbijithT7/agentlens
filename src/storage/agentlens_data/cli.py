from __future__ import annotations
import argparse, json
from pathlib import Path
import duckdb
from .ingest import ingest
from .queries import run_query, export_reports
from .evaluation import rule_based_score, ks_drift, proportion_drift

p=argparse.ArgumentParser(description="AgentLens storage and evaluation CLI")
s=p.add_subparsers(dest="cmd",required=True)
i=s.add_parser("ingest"); i.add_argument("source"); i.add_argument("--db",default="data/agentlens.duckdb"); i.add_argument("--parquet",default="data/spans.parquet")
r=s.add_parser("report"); r.add_argument("--db",default="data/agentlens.duckdb"); r.add_argument("--out",default="reports")
e=s.add_parser("score"); e.add_argument("actual"); e.add_argument("expected"); e.add_argument("--mode",choices=["exact","contains","regex"],default="exact")
d=s.add_parser("drift"); d.add_argument("--db",default="data/agentlens.duckdb"); d.add_argument("--run-a",default="run-baseline"); d.add_argument("--run-b",default="run-optimized")
a=p.parse_args()
if a.cmd=="ingest": print(f"Ingested {ingest(a.source,a.db,a.parquet)} spans")
elif a.cmd=="report": export_reports(a.db,a.out)
elif a.cmd=="score": print(json.dumps(rule_based_score(a.actual,a.expected,a.mode),indent=2))
elif a.cmd=="drift":
    con=duckdb.connect(a.db,read_only=True)
    la=con.execute("select latency_ms from spans where run_id=? and latency_ms is not null",[a.run_a]).fetchall()
    lb=con.execute("select latency_ms from spans where run_id=? and latency_ms is not null",[a.run_b]).fetchall()
    sa,ta=con.execute("select sum(case when error is null and coalesce(success,true) then 1 else 0 end), count(*) from spans where run_id=?",[a.run_a]).fetchone()
    sb,tb=con.execute("select sum(case when error is null and coalesce(success,true) then 1 else 0 end), count(*) from spans where run_id=?",[a.run_b]).fetchone()
    con.close()
    print(json.dumps({"latency":ks_drift([x[0] for x in la],[x[0] for x in lb]),
      "success_rate":proportion_drift(int(sa or 0),int(ta or 0),int(sb or 0),int(tb or 0))},indent=2))
