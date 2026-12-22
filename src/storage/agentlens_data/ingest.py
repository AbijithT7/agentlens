"""Ingest AgentLens flat JSON or OpenTelemetry Collector JSON into DuckDB + Parquet."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
from typing import Any, Iterable
import duckdb

COLUMNS = ["span_id", "trace_id", "run_id", "kind", "name", "start_time_unix_nano",
           "timestamp", "latency_ms", "model", "provider", "input_tokens",
           "output_tokens", "cost_usd", "success", "error", "num_returned",
           "index_name", "input", "output", "attributes_json"]

def _attrs(value: Any) -> dict:
    """Convert OTLP attribute arrays or ordinary dictionaries into a Python dict."""
    if isinstance(value, dict):
        return value
    out = {}
    for item in value or []:
        if isinstance(item, dict) and "key" in item:
            v = item.get("value", {})
            if isinstance(v, dict):
                v = next((v[k] for k in ("stringValue", "intValue", "doubleValue", "boolValue") if k in v), v)
            out[item["key"]] = v
    return out

def _otlp_spans(obj: dict) -> Iterable[dict]:
    for resource in obj.get("resourceSpans", []):
        resource_attrs = _attrs(resource.get("resource", {}).get("attributes"))
        for scope in resource.get("scopeSpans", resource.get("instrumentationLibrarySpans", [])):
            for span in scope.get("spans", []):
                a = {**resource_attrs, **_attrs(span.get("attributes"))}
                start = span.get("startTimeUnixNano")
                end = span.get("endTimeUnixNano")
                latency = ((int(end)-int(start))/1_000_000) if start and end else a.get("latency_ms")
                status = span.get("status", {})
                error = a.get("error") or (status.get("message") if status.get("code") in ("STATUS_CODE_ERROR", 2) else None)
                yield {
                    "span_id": span.get("spanId"), "trace_id": span.get("traceId"),
                    "run_id": a.get("agentlens.run.id", a.get("run_id", "unknown-run")),
                    "kind": a.get("agentlens.span.kind", a.get("span.kind", "unknown")),
                    "name": span.get("name", "unnamed"), "start_time_unix_nano": start,
                    "timestamp": (int(start)/1e9 if start else None), "latency_ms": latency,
                    "model": a.get("agentlens.model", a.get("model")),
                    "provider": a.get("agentlens.provider", a.get("provider")),
                    "input_tokens": a.get("agentlens.input_tokens", a.get("input_tokens", 0)),
                    "output_tokens": a.get("agentlens.output_tokens", a.get("output_tokens", 0)),
                    "cost_usd": a.get("agentlens.cost.usd", a.get("cost_usd", 0)),
                    "success": a.get("agentlens.success", a.get("success")),
                    "error": error, "num_returned": a.get("agentlens.retrieval.num_returned", a.get("num_returned")),
                    "index_name": a.get("agentlens.retrieval.index", a.get("index")),
                    "input": a.get("agentlens.input", a.get("input")),
                    "output": a.get("agentlens.output", a.get("output")),
                    "attributes_json": json.dumps(a, default=str),
                }

def load_records(path: str | Path) -> list[dict]:
    path = Path(path)
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    try:
        obj = json.loads(raw)
        if isinstance(obj, list):
            return [normalize_flat(x) for x in obj]
        if isinstance(obj, dict) and "resourceSpans" in obj:
            return [normalize_flat(x) for x in _otlp_spans(obj)]
        if isinstance(obj, dict) and "spans" in obj:
            return [normalize_flat(x) for x in obj["spans"]]
        return [normalize_flat(obj)]
    except json.JSONDecodeError:
        # JSON Lines: one flat span per line, or one OTLP object per line.
        records=[]
        for line in raw.splitlines():
            if line.strip():
                item=json.loads(line)
                records.extend([normalize_flat(x) for x in _otlp_spans(item)] if "resourceSpans" in item else [normalize_flat(item)])
        return records

def normalize_flat(x: dict) -> dict:
    get=lambda *keys, default=None: next((x[k] for k in keys if x.get(k) is not None), default)
    row={
        "span_id":get("span_id","spanId"), "trace_id":get("trace_id","traceId"),
        "run_id":get("run_id","agentlens.run.id",default="unknown-run"),
        "kind":get("kind","span.kind","agentlens.span.kind",default="unknown"),
        "name":get("name",default="unnamed"), "start_time_unix_nano":get("start_time_unix_nano"),
        "timestamp":get("timestamp"), "latency_ms":get("latency_ms"),
        "model":get("model","agentlens.model"), "provider":get("provider","agentlens.provider"),
        "input_tokens":get("input_tokens",default=0), "output_tokens":get("output_tokens",default=0),
        "cost_usd":get("cost_usd",default=0), "success":get("success"), "error":get("error"),
        "num_returned":get("num_returned"), "index_name":get("index","index_name"),
        "input":get("input"), "output":get("output"),
        "attributes_json":json.dumps(x,default=str),
    }
    for key in ("input_tokens","output_tokens","cost_usd","latency_ms","timestamp","num_returned"):
        if row[key] is not None: row[key]=float(row[key])
    if row["success"] is not None: row["success"]=bool(row["success"])
    return row

def ingest(source: str, db_path: str="data/agentlens.duckdb", parquet_path: str="data/spans.parquet") -> int:
    rows=load_records(source)
    if not rows: raise ValueError(f"No spans found in {source}")
    db=Path(db_path); pq=Path(parquet_path); db.parent.mkdir(parents=True,exist_ok=True); pq.parent.mkdir(parents=True,exist_ok=True)
    con=duckdb.connect(str(db))
    con.execute("""CREATE TABLE IF NOT EXISTS spans (
      span_id VARCHAR, trace_id VARCHAR, run_id VARCHAR, kind VARCHAR, name VARCHAR,
      start_time_unix_nano VARCHAR, timestamp DOUBLE, latency_ms DOUBLE, model VARCHAR,
      provider VARCHAR, input_tokens DOUBLE, output_tokens DOUBLE, cost_usd DOUBLE,
      success BOOLEAN, error VARCHAR, num_returned DOUBLE, index_name VARCHAR,
      input VARCHAR, output VARCHAR, attributes_json JSON)""")
    con.executemany(f"INSERT INTO spans ({','.join(COLUMNS)}) VALUES ({','.join(['?']*len(COLUMNS))})",
                    [[r.get(c) for c in COLUMNS] for r in rows])
    con.execute(f"COPY (SELECT * FROM spans) TO '{pq.as_posix()}' (FORMAT PARQUET)")
    con.close()
    return len(rows)

if __name__ == "__main__":
    p=argparse.ArgumentParser(); p.add_argument("source"); p.add_argument("--db",default="data/agentlens.duckdb"); p.add_argument("--parquet",default="data/spans.parquet")
    a=p.parse_args(); print(f"Ingested {ingest(a.source,a.db,a.parquet)} spans")
