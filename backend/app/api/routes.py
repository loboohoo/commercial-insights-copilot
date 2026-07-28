"""
FastAPI query and schema routes.

POST /api/query   — runs the full LangGraph pipeline for a user question
GET  /api/health  — liveness check with DB row counts
GET  /api/schema  — returns the active schema (built-in or session-uploaded)
"""
from __future__ import annotations
import time
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.graph import build_graph
from app.agents.state import PipelineState
from app.charts.generator import generate_chart
from app.db.connection import get_connection
from app.db.schema import SCHEMA_REGISTRY
from app.db.upload_handler import get_session_schema
from app.llm.factory import get_provider

router = APIRouter()

# ── Request / Response models ─────────────────────────────────────────────────

class QueryRequest(BaseModel):
    question:  str = Field(..., min_length=3, max_length=2000)
    session_id: str = Field(default="default")
    data_mode: str = Field(default="builtin")  # "builtin" | "upload"


class QueryResponse(BaseModel):
    question:    str
    report:      dict[str, Any]
    chart:       dict[str, Any] | None
    trace:       list[dict[str, Any]]
    elapsed_ms:  int
    data_mode:   str
    error:       str | None = None


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/query", response_model=QueryResponse)
def run_query(req: QueryRequest) -> QueryResponse:
    """
    Run the full multi-agent pipeline for a natural-language question.

    Steps:
      1. Resolve the active schema (built-in CRM or session-uploaded tables)
      2. Invoke the LangGraph pipeline
      3. Generate a Plotly chart from results + report's chart_spec
      4. Return report, chart JSON, and full agent trace
    """
    t0 = time.time()

    # ── Resolve schema ─────────────────────────────────────────────────────
    if req.data_mode == "upload":
        active_schema = get_session_schema(req.session_id)
        if not active_schema:
            raise HTTPException(
                status_code=400,
                detail=(
                    "No uploaded tables found for this session. "
                    "Please upload a CSV or Excel file first."
                ),
            )
    else:
        active_schema = SCHEMA_REGISTRY

    # ── Build initial state ────────────────────────────────────────────────
    initial_state: PipelineState = {
        "user_query":        req.question,
        "session_id":        req.session_id,
        "data_mode":         req.data_mode,
        "active_schema":     active_schema,
        "plan":              {},
        "generated_sql":     "",
        "validation_result": {},
        "query_result":      [],
        "insights":          {},
        "report":            {},
        "retry_count":       0,
        "error":             None,
        "trace":             [],
    }

    # ── Run pipeline ───────────────────────────────────────────────────────
    try:
        provider = get_provider()
        graph    = build_graph(provider, get_connection())
        final_state: PipelineState = graph.invoke(initial_state)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Pipeline error: {exc}")

    # ── Generate chart ─────────────────────────────────────────────────────
    chart_json = None
    report     = final_state.get("report", {})
    if final_state.get("query_result") and report.get("chart_spec"):
        chart_json = generate_chart(
            rows=final_state["query_result"],
            chart_spec=report["chart_spec"],
        )

    elapsed_ms = int((time.time() - t0) * 1000)

    return QueryResponse(
        question=req.question,
        report=report,
        chart=chart_json,
        trace=[dict(t) for t in final_state.get("trace", [])],
        elapsed_ms=elapsed_ms,
        data_mode=req.data_mode,
        error=final_state.get("error"),
    )


@router.get("/health")
def health_check() -> dict:
    """Liveness endpoint with basic DB statistics."""
    try:
        conn = get_connection()
        tables = {}
        for table in ["dim_region", "dim_product", "dim_rep", "fact_sales", "fact_crm_activity"]:
            try:
                count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                tables[table] = count
            except Exception:
                tables[table] = "missing"
        return {"status": "ok", "db": "connected", "tables": tables}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


@router.get("/schema")
def get_schema(session_id: str = "default", data_mode: str = "builtin") -> dict:
    """Return the active schema for UI display."""
    if data_mode == "upload":
        schema = get_session_schema(session_id)
    else:
        schema = SCHEMA_REGISTRY
    return {"schema": schema, "data_mode": data_mode}
