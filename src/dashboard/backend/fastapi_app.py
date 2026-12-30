"""FastAPI backend for the AgentLens observability & evaluation dashboard."""

from __future__ import annotations

from contextlib import asynccontextmanager
import os
from pathlib import Path
import sys
import threading
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

BACKEND_DIR = Path(__file__).resolve().parent
DASHBOARD_DIR = BACKEND_DIR.parent
SRC_DIR = DASHBOARD_DIR.parent
REPO_ROOT = SRC_DIR.parent
SDK_DIR = SRC_DIR / "sdk"

for p in (SDK_DIR, SRC_DIR, REPO_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
except ImportError:
    pass

from agentlens.exporters.duckdb_exporter import close_duckdb_connection  # noqa: E402
from src.dashboard.backend.duckdb_store import (  # noqa: E402
    DEFAULT_EVAL_DB_PATH,
    DEFAULT_LIVE_DB_PATH,
    DuckDBTraceStore,
)
from src.dashboard.backend.schemas import (  # noqa: E402
    CustomRunRequest,
    CustomRunResponse,
    DeleteRunsRequest,
    DeleteRunsResponse,
    DemoRunRequest,
    DemoRunResponse,
    EvalAnalyticsResponse,
    HealthResponse,
    RunComparisonResponse,
    RunsListResponse,
    RunTracesResponse,
    TraceDetailResponse,
)


def create_app(
    live_db_path: Optional[Path | str] = None,
    eval_db_path: Optional[Path | str] = None,
    seed_if_empty: bool = True,
) -> FastAPI:
    """Create a configured FastAPI app bound to a DuckDB live trace store."""
    resolved_live = Path(
        live_db_path or os.environ.get("AGENTLENS_DUCKDB_PATH", str(DEFAULT_LIVE_DB_PATH))
    )
    resolved_eval = Path(
        eval_db_path or os.environ.get("AGENTLENS_EVAL_DB_PATH", str(DEFAULT_EVAL_DB_PATH))
    )

    store_lock = threading.Lock()
    store_holder: dict[str, Optional[DuckDBTraceStore]] = {"store": None}

    def get_store() -> DuckDBTraceStore:
        with store_lock:
            if store_holder["store"] is None:
                store_holder["store"] = DuckDBTraceStore(
                    live_db_path=resolved_live,
                    eval_db_path=resolved_eval,
                    seed_if_empty=seed_if_empty,
                )
            return store_holder["store"]

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        get_store()
        try:
            yield
        finally:
            if store_holder["store"] is not None:
                close_duckdb_connection(store_holder["store"].db_path)

    api = FastAPI(
        title="AgentLens API",
        description="FastAPI + DuckDB observability and evaluation backend for AgentLens",
        version="0.2.0",
        lifespan=lifespan,
    )
    api.state.get_store = get_store

    api.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @api.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(**get_store().health_info())

    @api.get("/api/runs", response_model=RunsListResponse)
    def list_runs() -> RunsListResponse:
        return RunsListResponse(runs=get_store().list_runs())

    @api.delete("/api/runs", response_model=DeleteRunsResponse)
    def delete_all_runs(all: bool = Query(default=False)) -> DeleteRunsResponse:
        if not all:
            raise HTTPException(
                status_code=400,
                detail="Pass ?all=true to delete all runs, or use POST /api/runs/delete.",
            )
        return DeleteRunsResponse(**get_store().delete_runs(delete_all=True))

    @api.post("/api/runs/delete", response_model=DeleteRunsResponse)
    def delete_runs_bulk(body: DeleteRunsRequest) -> DeleteRunsResponse:
        try:
            return DeleteRunsResponse(
                **get_store().delete_runs(run_ids=body.run_ids, delete_all=body.delete_all)
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.delete("/api/runs/{run_id}", response_model=DeleteRunsResponse)
    def delete_single_run(run_id: str) -> DeleteRunsResponse:
        try:
            return DeleteRunsResponse(**get_store().delete_run(run_id))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @api.get("/api/runs/{run_id}/traces", response_model=RunTracesResponse)
    def list_traces_for_run(run_id: str) -> RunTracesResponse:
        return RunTracesResponse(run_id=run_id, traces=get_store().list_traces_for_run(run_id))

    @api.get("/api/traces/{trace_id}", response_model=TraceDetailResponse)
    def get_trace_detail(trace_id: str) -> TraceDetailResponse:
        detail = get_store().get_trace_detail(trace_id)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found.")
        return TraceDetailResponse(**detail)

    @api.post("/api/demo/run", response_model=DemoRunResponse)
    def run_demo_pipeline(body: DemoRunRequest) -> DemoRunResponse:
        try:
            result = get_store().run_demo_pipeline(
                pipeline=body.pipeline,
                run_id=body.run_id,
                session_id=body.session_id,
            )
            return DemoRunResponse(**result)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.post("/api/run_custom", response_model=CustomRunResponse)
    def run_custom_prompt(body: CustomRunRequest) -> CustomRunResponse:
        try:
            result = get_store().run_custom_prompt(
                prompt=body.prompt,
                pipeline=body.pipeline,
                provider=body.provider,
            )
            return CustomRunResponse(**result)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @api.get("/api/analytics/eval", response_model=EvalAnalyticsResponse)
    def analytics_eval() -> EvalAnalyticsResponse:
        return EvalAnalyticsResponse(**get_store().get_eval_analytics())

    @api.get("/api/analytics/compare", response_model=RunComparisonResponse)
    def analytics_compare(
        run_a: Optional[str] = Query(default=None),
        run_b: Optional[str] = Query(default=None),
    ) -> RunComparisonResponse:
        try:
            return RunComparisonResponse(**get_store().compare_runs(run_a=run_a, run_b=run_b))
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return api


app = create_app()

if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host="127.0.0.1", port=port)
