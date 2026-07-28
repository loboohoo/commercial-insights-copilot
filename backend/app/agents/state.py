"""
LangGraph pipeline state definition.

PipelineState is the single shared dict that flows through every agent node
in the graph. Each agent reads from and appends to this state — nothing is
passed between agents directly.

The `trace` list records every agent's steps for display in the UI's
Agent Reasoning Trace panel.
"""
from __future__ import annotations
from typing import Any, Optional
from typing_extensions import TypedDict


class TraceStep(TypedDict):
    """A single recorded step from one agent."""
    agent:    str           # e.g. "Planner", "Data Agent"
    step:     str           # e.g. "Building plan", "Generating SQL"
    content:  str           # Human-readable description or output excerpt
    status:   str           # "running" | "success" | "warning" | "error"
    metadata: dict[str, Any]  # Optional extra data (e.g. token counts)


class PipelineState(TypedDict):
    """
    Shared state passed between all LangGraph agent nodes.

    Fields are populated progressively as the graph executes.
    """
    # ── Input ──────────────────────────────────────────────────────────────
    user_query:   str        # Original natural-language question
    session_id:   str        # Browser session UUID (for upload routing)
    data_mode:    str        # "builtin" | "upload"

    # ── Schema context (resolved before graph runs) ────────────────────────
    active_schema: dict[str, dict[str, str]]  # {table: {col: type}}

    # ── Agent outputs ──────────────────────────────────────────────────────
    plan:              dict[str, Any]   # Planner Agent output
    generated_sql:     str              # Data/SQL Agent output
    validation_result: dict[str, Any]  # Validation Agent output
    query_result:      list[dict]       # Raw rows from DuckDB
    insights:          dict[str, Any]  # Insight Agent output
    report:            dict[str, Any]  # Report Agent output

    # ── Control flow ────────────────────────────────────────────────────────
    retry_count: int            # Number of SQL regeneration retries
    error:       Optional[str]  # Set when pipeline terminates with an error

    # ── Observability ───────────────────────────────────────────────────────
    trace: list[TraceStep]      # Running log of all agent steps (append-only)
