"""Thread-safe DuckDB analytical storage layer for the AgentLens FastAPI backend.

Maintains a dedicated DuckDB file (`database/agentlens_traces.duckdb`) for live
dashboard traces while reading the benchmark DB (`database/agentlens.db`) in
strict read-only mode for evaluation analytics.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

import duckdb
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent
DASHBOARD_DIR = BACKEND_DIR.parent
SRC_DIR = DASHBOARD_DIR.parent
REPO_ROOT = SRC_DIR.parent
SDK_DIR = SRC_DIR / "sdk"

for p in (SDK_DIR, SRC_DIR, REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from agentlens import AgentLens, Attrs, run_context  # noqa: E402
from agentlens.decorators import set_active_tracer_provider  # noqa: E402
from agentlens.exporters.duckdb_exporter import get_duckdb_connection  # noqa: E402
from sdk.demo_pipelines import execute_named_pipeline  # noqa: E402

DEFAULT_LIVE_DB_PATH = REPO_ROOT / "database" / "agentlens_traces.duckdb"
DEFAULT_EVAL_DB_PATH = REPO_ROOT / "database" / "agentlens.db"
DEFAULT_EVAL_SUMMARY_CSV = REPO_ROOT / "outputs" / "results" / "evaluation_summary.csv"


def _parse_attrs(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _extract_tokens(attrs: Dict[str, Any], row_in: int = 0, row_out: int = 0) -> tuple[int, int]:
    """Read token counts consistently across legacy `llm.*` and `agentlens.tokens.*` keys."""
    in_tok = row_in
    out_tok = row_out
    if in_tok == 0:
        raw_in = attrs.get(Attrs.TOKENS_INPUT)
        if raw_in is None:
            raw_in = attrs.get("llm.input_tokens")
        if raw_in is not None:
            in_tok = int(raw_in)
    if out_tok == 0:
        raw_out = attrs.get(Attrs.TOKENS_OUTPUT)
        if raw_out is None:
            raw_out = attrs.get("llm.output_tokens")
        if raw_out is not None:
            out_tok = int(raw_out)
    return in_tok, out_tok


def _extract_cost(attrs: Dict[str, Any], row_cost: float = 0.0) -> float:
    if row_cost:
        return float(row_cost)
    raw = attrs.get(Attrs.COST_USD)
    return float(raw) if raw is not None else 0.0


def _normalize_response_text(value: Any) -> str:
    """Convert LangChain string or structured content blocks into clean plain text."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: List[str] = []
        for item in value:
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
            else:
                parts.append(str(item))
        return "\n".join(p for p in parts if p).strip()
    return str(value)


class DuckDBTraceStore:
    """Thread-safe DuckDB repository for traces, spans, demos, and analytics."""

    def __init__(
        self,
        live_db_path: Path | str = DEFAULT_LIVE_DB_PATH,
        eval_db_path: Path | str = DEFAULT_EVAL_DB_PATH,
        seed_if_empty: bool = True,
    ) -> None:
        self.db_path = Path(live_db_path)
        self.eval_db_path = Path(eval_db_path)
        self._lens = AgentLens(
            service_name="agentlens-demo-agent",
            exporter=f"duckdb:///{self.db_path}",
        )
        if seed_if_empty:
            self._seed_if_empty()

    def _query_dicts(self, sql: str, params: list[Any] | None = None) -> List[Dict[str, Any]]:
        conn, lock = get_duckdb_connection(self.db_path)
        with lock:
            cur = conn.execute(sql, params or [])
            cols = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
        return [dict(zip(cols, row)) for row in rows]

    def _seed_if_empty(self) -> None:
        rows = self._query_dicts("SELECT COUNT(*) AS cnt FROM spans")
        if rows and int(rows[0]["cnt"]) > 0:
            return
        set_active_tracer_provider(self._lens.provider)
        execute_named_pipeline("react", run_id="run-baseline-v1", session_id="sess-demo-01")
        execute_named_pipeline("rag", run_id="run-baseline-v1", session_id="sess-demo-02")
        execute_named_pipeline("multimodal", run_id="run-multimodal-v2", session_id="sess-voice-01")
        execute_named_pipeline("failure", run_id="run-multimodal-v2", session_id="sess-voice-02")
        self._lens.flush()

    def health_info(self) -> Dict[str, Any]:
        rows = self._query_dicts("SELECT COUNT(*) AS cnt FROM spans")
        span_count = int(rows[0]["cnt"]) if rows else 0
        eval_ok = False
        if self.eval_db_path.exists():
            con = None
            try:
                con = duckdb.connect(str(self.eval_db_path), read_only=True)
                tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
                eval_ok = {"samsung_eval", "samsung_traces"}.issubset(tables)
            except Exception:
                eval_ok = False
            finally:
                if con is not None:
                    con.close()
        return {
            "status": "ok",
            "backend": "fastapi",
            "live_db_path": str(self.db_path),
            "live_db_connected": True,
            "live_span_count": span_count,
            "eval_db_path": str(self.eval_db_path),
            "eval_db_available": eval_ok,
        }

    def list_runs(self) -> List[Dict[str, Any]]:
        rows = self._query_dicts(
            """
            SELECT
                run_id,
                COUNT(DISTINCT trace_id) AS trace_count,
                COUNT(*) AS span_count,
                SUM(CASE WHEN status_code = 'ERROR' THEN 1 ELSE 0 END) AS error_spans,
                SUM(input_tokens + output_tokens) AS total_tokens,
                SUM(cost_usd) AS total_cost_usd,
                ROUND(AVG(latency_ms), 3) AS avg_latency_ms,
                MAX(created_at) AS latest_at
            FROM spans
            GROUP BY run_id
            ORDER BY latest_at DESC
            """
        )
        runs: List[Dict[str, Any]] = []
        for r in rows:
            err = int(r["error_spans"] or 0)
            runs.append(
                {
                    "run_id": str(r["run_id"]),
                    "trace_count": int(r["trace_count"] or 0),
                    "span_count": int(r["span_count"] or 0),
                    "error_spans": err,
                    "status": "ERROR" if err > 0 else "OK",
                    "total_tokens": int(r["total_tokens"] or 0),
                    "total_cost_usd": round(float(r["total_cost_usd"] or 0.0), 6),
                    "avg_latency_ms": (
                        round(float(r["avg_latency_ms"]), 3)
                        if r["avg_latency_ms"] is not None
                        else None
                    ),
                    "latest_at": str(r["latest_at"]) if r["latest_at"] is not None else None,
                }
            )
        return runs

    def delete_runs(
        self,
        run_ids: Optional[List[str]] = None,
        delete_all: bool = False,
    ) -> Dict[str, Any]:
        """Delete all recorded runs or a specific set of run_ids from live DuckDB."""
        conn, lock = get_duckdb_connection(self.db_path)
        if delete_all:
            with lock:
                rows = conn.execute("SELECT DISTINCT run_id FROM spans").fetchall()
                existing_ids = [str(r[0]) for r in rows]
                cnt_row = conn.execute("SELECT COUNT(*) FROM spans").fetchone()
                deleted_spans = int(cnt_row[0]) if cnt_row else 0
                if deleted_spans > 0:
                    conn.execute("DELETE FROM spans")
            return {
                "deleted_runs": len(existing_ids),
                "deleted_spans": deleted_spans,
                "run_ids": existing_ids,
            }

        clean_ids = list(dict.fromkeys(rid.strip() for rid in (run_ids or []) if rid and rid.strip()))
        if not clean_ids:
            raise ValueError("Provide at least one run_id or set delete_all=True.")

        placeholders = ", ".join(["?"] * len(clean_ids))
        with lock:
            rows = conn.execute(
                f"SELECT DISTINCT run_id FROM spans WHERE run_id IN ({placeholders})",
                clean_ids,
            ).fetchall()
            found_ids = [str(r[0]) for r in rows]
            cnt_row = conn.execute(
                f"SELECT COUNT(*) FROM spans WHERE run_id IN ({placeholders})",
                clean_ids,
            ).fetchone()
            deleted_spans = int(cnt_row[0]) if cnt_row else 0
            if deleted_spans > 0:
                conn.execute(
                    f"DELETE FROM spans WHERE run_id IN ({placeholders})",
                    clean_ids,
                )
        return {
            "deleted_runs": len(found_ids),
            "deleted_spans": deleted_spans,
            "run_ids": found_ids,
        }

    def delete_run(self, run_id: str) -> Dict[str, Any]:
        """Delete a single run_id and all of its spans from live DuckDB."""
        result = self.delete_runs(run_ids=[run_id], delete_all=False)
        if result["deleted_spans"] == 0:
            raise LookupError(f"Run '{run_id}' not found.")
        return result

    def list_traces_for_run(self, run_id: str) -> List[Dict[str, Any]]:
        rows = self._query_dicts(
            """
            SELECT *
            FROM spans
            WHERE run_id = ?
            ORDER BY start_time_ns ASC
            """,
            [run_id],
        )
        traces_map: Dict[str, List[Dict[str, Any]]] = {}
        for row in rows:
            traces_map.setdefault(str(row["trace_id"]), []).append(row)

        traces: List[Dict[str, Any]] = []
        for trace_id, span_rows in traces_map.items():
            min_start = min(int(r["start_time_ns"]) for r in span_rows)
            max_end = max(int(r["end_time_ns"]) for r in span_rows)
            duration_ms = round((max_end - min_start) / 1_000_000.0, 3)

            root = next((r for r in span_rows if r["parent_span_id"] is None), span_rows[0])
            has_error = any(r["status_code"] == "ERROR" for r in span_rows)

            total_cost = 0.0
            total_tokens = 0
            kinds: Dict[str, int] = {}
            for r in span_rows:
                k = str(r["span_kind"])
                kinds[k] = kinds.get(k, 0) + 1
                attrs = _parse_attrs(r.get("attributes_json"))
                in_tok, out_tok = _extract_tokens(
                    attrs, int(r.get("input_tokens") or 0), int(r.get("output_tokens") or 0)
                )
                total_tokens += in_tok + out_tok
                total_cost += _extract_cost(attrs, float(r.get("cost_usd") or 0.0))

            traces.append(
                {
                    "trace_id": trace_id,
                    "run_id": run_id,
                    "session_id": str(root["session_id"]),
                    "root_name": str(root["name"]),
                    "service_name": str(root["service_name"]),
                    "span_count": len(span_rows),
                    "duration_ms": duration_ms,
                    "total_cost_usd": round(total_cost, 6),
                    "total_tokens": total_tokens,
                    "status": "ERROR" if has_error else "OK",
                    "kinds": kinds,
                    "created_at": str(root["created_at"]),
                }
            )

        traces.sort(key=lambda t: t["created_at"], reverse=True)
        return traces

    def get_trace_detail(self, trace_id: str) -> Optional[Dict[str, Any]]:
        rows = self._query_dicts(
            """
            SELECT *
            FROM spans
            WHERE trace_id = ?
            ORDER BY start_time_ns ASC
            """,
            [trace_id],
        )
        if not rows:
            return None

        min_start = min(int(r["start_time_ns"]) for r in rows)
        max_end = max(int(r["end_time_ns"]) for r in rows)
        total_duration_ms = max(0.001, round((max_end - min_start) / 1_000_000.0, 3))

        by_id: Dict[str, Dict[str, Any]] = {}
        children_map: Dict[Optional[str], List[str]] = {}
        total_cost = 0.0
        total_tokens = 0

        for r in rows:
            attrs = _parse_attrs(r.get("attributes_json"))
            in_tok, out_tok = _extract_tokens(
                attrs, int(r.get("input_tokens") or 0), int(r.get("output_tokens") or 0)
            )
            cost_val = _extract_cost(attrs, float(r.get("cost_usd") or 0.0))
            total_tokens += in_tok + out_tok
            total_cost += cost_val

            start_offset_ms = round((int(r["start_time_ns"]) - min_start) / 1_000_000.0, 3)
            span_dur_ms = round((int(r["end_time_ns"]) - int(r["start_time_ns"])) / 1_000_000.0, 3)

            item = {
                "span_id": str(r["span_id"]),
                "trace_id": str(r["trace_id"]),
                "parent_span_id": r["parent_span_id"],
                "name": str(r["name"]),
                "service_name": str(r["service_name"]),
                "span_kind": str(r["span_kind"]),
                "run_id": str(r["run_id"]),
                "session_id": str(r["session_id"]),
                "start_offset_ms": start_offset_ms,
                "duration_ms": span_dur_ms,
                "latency_ms": float(r["latency_ms"]),
                "status_code": str(r["status_code"]),
                "status_message": r.get("status_message"),
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "cost_usd": round(cost_val, 6),
                "attributes": attrs,
                "depth": 0,
            }
            by_id[item["span_id"]] = item
            children_map.setdefault(r["parent_span_id"], []).append(item["span_id"])

        ordered_spans: List[Dict[str, Any]] = []
        visited = set()

        def dfs(span_id: str, depth: int) -> None:
            if span_id in visited:
                return
            visited.add(span_id)
            node = by_id[span_id]
            node["depth"] = depth
            ordered_spans.append(node)
            for child_id in children_map.get(span_id, []):
                dfs(child_id, depth + 1)

        roots = [str(r["span_id"]) for r in rows if r["parent_span_id"] not in by_id]
        for root_id in roots:
            dfs(root_id, 0)
        for r in rows:
            sid = str(r["span_id"])
            if sid not in visited:
                dfs(sid, 0)

        return {
            "trace_id": trace_id,
            "run_id": str(rows[0]["run_id"]),
            "session_id": str(rows[0]["session_id"]),
            "total_duration_ms": total_duration_ms,
            "total_cost_usd": round(total_cost, 6),
            "total_tokens": total_tokens,
            "span_count": len(ordered_spans),
            "spans": ordered_spans,
        }

    def run_demo_pipeline(
        self,
        pipeline: str,
        run_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        set_active_tracer_provider(self._lens.provider)
        result = execute_named_pipeline(pipeline, run_id=run_id, session_id=session_id)
        self._lens.flush()
        return result

    def run_custom_prompt(
        self,
        prompt: str,
        pipeline: str = "rag",
        provider: str = "mock",
    ) -> Dict[str, Any]:
        from src.pipelines.rag_tool.rag_tool_agent import (
            default_rag_mock_responses,
            run_rag_tool_pipeline,
        )
        from src.pipelines.react.instrumentation import instrument_langchain
        from src.pipelines.react.model_config import get_chat_model
        from src.pipelines.react.react_agent import (
            default_mock_responses,
            run_react_pipeline,
        )

        run_id = f"custom-{pipeline}-{provider}"
        handler = instrument_langchain(
            exporter=f"duckdb:///{self.db_path}",
            trace_name=f"custom_{pipeline}_{provider}",
        )
        if provider == "mock":
            mock_resps = (
                default_rag_mock_responses()
                if pipeline == "rag"
                else default_mock_responses()
            )
            llm = get_chat_model(provider="mock", mock_responses=mock_resps)
        else:
            llm = get_chat_model(provider=provider)

        with run_context(run_id=run_id):
            if pipeline == "rag":
                out = run_rag_tool_pipeline(query=prompt, model=llm, callbacks=[handler])
            else:
                out = run_react_pipeline(query=prompt, model=llm, callbacks=[handler])

        trace_id = handler.last_trace_id
        detail = self.get_trace_detail(trace_id) if trace_id else None
        is_mock = provider == "mock"

        model_name = "DeterministicMockChatModel" if is_mock else provider
        latency_ms: Optional[float] = detail["total_duration_ms"] if detail else None
        status = "OK"
        in_tokens: Optional[int] = None
        out_tokens: Optional[int] = None
        total_tokens: Optional[int] = None
        cost_usd: Optional[float] = None

        if detail:
            spans = detail.get("spans", [])
            if any(s.get("status_code") == "ERROR" for s in spans):
                status = "ERROR"
            llm_spans = [s for s in spans if s.get("span_kind") == "llm"]
            if llm_spans:
                first_attrs = llm_spans[0].get("attributes") or {}
                model_name = str(
                    first_attrs.get(Attrs.MODEL_NAME)
                    or first_attrs.get("llm.model")
                    or llm_spans[0].get("name")
                    or model_name
                )
            if not is_mock:
                sum_in = sum(int(s.get("input_tokens") or 0) for s in spans)
                sum_out = sum(int(s.get("output_tokens") or 0) for s in spans)
                sum_tot = sum_in + sum_out
                if sum_tot > 0:
                    in_tokens = sum_in
                    out_tokens = sum_out
                    total_tokens = sum_tot
                raw_cost = float(detail.get("total_cost_usd") or 0.0)
                if raw_cost > 0.0:
                    cost_usd = round(raw_cost, 8)

        return {
            "response": _normalize_response_text(out.get("response")),
            "trace_id": trace_id,
            "run_id": run_id,
            "pipeline": pipeline,
            "provider": provider,
            "model_name": model_name,
            "execution_mode": "mock" if is_mock else "live_api",
            "status": status,
            "latency_ms": latency_ms,
            "input_tokens": in_tokens,
            "output_tokens": out_tokens,
            "total_tokens": total_tokens,
            "cost_usd": cost_usd,
        }

    def get_eval_analytics(self) -> Dict[str, Any]:
        if not self.eval_db_path.exists():
            return {
                "available": False,
                "source_db": str(self.eval_db_path),
                "threshold": 0.60,
                "total_eval_records": 0,
                "total_mock_spans": 0,
                "models": [],
                "scenarios": [],
            }

        con = duckdb.connect(str(self.eval_db_path), read_only=True)
        try:
            tables = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
            if not {"samsung_eval", "samsung_traces"}.issubset(tables):
                return {
                    "available": False,
                    "source_db": str(self.eval_db_path),
                    "threshold": 0.60,
                    "total_eval_records": 0,
                    "total_mock_spans": 0,
                    "models": [],
                    "scenarios": [],
                }

            total_eval = int(con.execute("SELECT COUNT(*) FROM samsung_eval").fetchone()[0])
            total_mock = int(con.execute("SELECT COUNT(*) FROM samsung_traces").fetchone()[0])

            models_df = con.execute(
                """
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
                """
            ).fetchdf()

            scenarios_df = con.execute(
                """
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
                """
            ).fetchdf()
        finally:
            con.close()

        extra_by_model: Dict[str, Dict[str, Any]] = {}
        if DEFAULT_EVAL_SUMMARY_CSV.exists():
            csv_df = pd.read_csv(DEFAULT_EVAL_SUMMARY_CSV)
            for row in csv_df.to_dict(orient="records"):
                extra_by_model[str(row["model_id"])] = row

        models: List[Dict[str, Any]] = []
        for row in models_df.to_dict(orient="records"):
            extra = extra_by_model.get(str(row["model_id"]), {})
            models.append(
                {
                    "model_name": str(row["model_name"]),
                    "model_id": str(row["model_id"]),
                    "total_records": int(row["total_records"]),
                    "valid_retrievals": int(row["valid_retrievals"]),
                    "excluded_failures": int(row["excluded_failures"]),
                    "tp": int(row["tp"]),
                    "tn": int(row["tn"]),
                    "fp": int(row["fp"]),
                    "fn": int(row["fn"]),
                    "accuracy_at_0_60": float(row["accuracy_at_0_60"]),
                    "avg_simulated_latency_ms": float(row["avg_simulated_latency_ms"]),
                    "roc_auc": float(extra["roc_auc"]) if "roc_auc" in extra and pd.notna(extra["roc_auc"]) else None,
                    "pr_average_precision": (
                        float(extra["pr_average_precision"])
                        if "pr_average_precision" in extra and pd.notna(extra["pr_average_precision"])
                        else None
                    ),
                    "precision": float(extra["precision"]) if "precision" in extra and pd.notna(extra["precision"]) else None,
                    "recall": float(extra["recall"]) if "recall" in extra and pd.notna(extra["recall"]) else None,
                    "f1_score": float(extra["f1_score"]) if "f1_score" in extra and pd.notna(extra["f1_score"]) else None,
                }
            )

        scenarios: List[Dict[str, Any]] = []
        for row in scenarios_df.to_dict(orient="records"):
            scenarios.append(
                {
                    "scenario": str(row["scenario"]),
                    "synthetic_eval_count": int(row["synthetic_eval_count"]),
                    "avg_simulated_eval_ms": float(row["avg_simulated_eval_ms"]),
                    "mock_trace_count": (
                        int(row["mock_trace_count"]) if pd.notna(row["mock_trace_count"]) else None
                    ),
                    "avg_measured_mock_ms": (
                        float(row["avg_measured_mock_ms"])
                        if pd.notna(row["avg_measured_mock_ms"])
                        else None
                    ),
                }
            )

        return {
            "available": True,
            "source_db": str(self.eval_db_path),
            "threshold": 0.60,
            "total_eval_records": total_eval,
            "total_mock_spans": total_mock,
            "models": models,
            "scenarios": scenarios,
        }

    def get_run_snapshot(self, run_id: str) -> Optional[Dict[str, Any]]:
        rows = self._query_dicts(
            """
            SELECT
                run_id,
                COUNT(DISTINCT trace_id) AS trace_count,
                COUNT(*) AS span_count,
                SUM(CASE WHEN status_code = 'ERROR' THEN 1 ELSE 0 END) AS error_spans,
                AVG(latency_ms) AS avg_latency_ms,
                quantile_cont(latency_ms, 0.50) AS p50_latency_ms,
                quantile_cont(latency_ms, 0.95) AS p95_latency_ms,
                SUM(input_tokens + output_tokens) AS total_tokens,
                SUM(cost_usd) AS total_cost_usd
            FROM spans
            WHERE run_id = ?
            GROUP BY run_id
            """,
            [run_id],
        )
        if not rows:
            return None
        r = rows[0]
        span_count = int(r["span_count"] or 0)
        error_spans = int(r["error_spans"] or 0)
        err_rate = round(error_spans / span_count, 4) if span_count else None
        succ_rate = round((span_count - error_spans) / span_count, 4) if span_count else None
        return {
            "run_id": str(r["run_id"]),
            "trace_count": int(r["trace_count"] or 0),
            "span_count": span_count,
            "error_spans": error_spans,
            "success_rate": succ_rate,
            "error_rate": err_rate,
            "avg_latency_ms": round(float(r["avg_latency_ms"]), 3) if r["avg_latency_ms"] is not None else None,
            "p50_latency_ms": round(float(r["p50_latency_ms"]), 3) if r["p50_latency_ms"] is not None else None,
            "p95_latency_ms": round(float(r["p95_latency_ms"]), 3) if r["p95_latency_ms"] is not None else None,
            "total_tokens": int(r["total_tokens"] or 0),
            "total_cost_usd": round(float(r["total_cost_usd"] or 0.0), 6),
        }

    def compare_runs(self, run_a: Optional[str] = None, run_b: Optional[str] = None) -> Dict[str, Any]:
        runs = self.list_runs()
        if not run_a or not run_b:
            if len(runs) < 2:
                raise ValueError("At least two recorded runs are required for comparison.")
            run_a = run_a or runs[0]["run_id"]
            run_b = run_b or runs[1]["run_id"]

        snap_a = self.get_run_snapshot(run_a)
        if snap_a is None:
            raise LookupError(f"Run '{run_a}' not found.")
        snap_b = self.get_run_snapshot(run_b)
        if snap_b is None:
            raise LookupError(f"Run '{run_b}' not found.")

        def _delta(key: str) -> Optional[float]:
            va, vb = snap_a.get(key), snap_b.get(key)
            if va is None or vb is None:
                return None
            return round(float(vb) - float(va), 6)

        return {
            "run_a": snap_a,
            "run_b": snap_b,
            "deltas": {
                "avg_latency_ms": _delta("avg_latency_ms"),
                "p50_latency_ms": _delta("p50_latency_ms"),
                "p95_latency_ms": _delta("p95_latency_ms"),
                "total_tokens": _delta("total_tokens"),
                "total_cost_usd": _delta("total_cost_usd"),
                "error_rate": _delta("error_rate"),
            },
        }
