"""
LangGraph pipeline graph assembly.

Wires the five agent nodes into a StateGraph with the following topology:

  START
    │
    ▼
  planner
    │
    ▼
  data_agent ◄──────────────────────────────┐
    │                                        │
    ▼                                        │
  validation_agent                          │
    │                                        │
    ├── [PASS]  ──────► insight_agent        │
    │                        │               │
    ├── [FAIL, retry < 2] ───┘ (loop back)  │
    │                                        │
    └── [FAIL, retry >= 2] ──► END (error)  │
                                             │
  insight_agent ──────────────────────────────
    │
    ▼
  report_agent
    │
    ▼
  END

The MAX_RETRIES constant controls the validation-retry limit.
"""
from __future__ import annotations
from langgraph.graph import StateGraph, END

from app.agents.state import PipelineState
from app.agents.planner import make_planner_node
from app.agents.data_agent import make_data_agent_node
from app.agents.validation_agent import make_validation_node
from app.agents.insight_agent import make_insight_node
from app.agents.report_agent import make_report_node
from app.llm.base import LLMProvider

import duckdb

MAX_RETRIES = 2


def _route_validation(state: PipelineState) -> str:
    """
    Conditional edge after the Validation Agent.

    Returns the name of the next node:
      - "insight_agent" if validation passed
      - "data_agent"    if failed but retries remain
      - END             if failed and retries exhausted
    """
    val   = state.get("validation_result", {})
    retry = state.get("retry_count", 0)
    error = state.get("error")

    if error:
        return END

    if val.get("passed"):
        return "insight_agent"
    elif retry < MAX_RETRIES:
        return "data_agent"   # retry loop
    else:
        return END            # give up after MAX_RETRIES


def build_graph(
    provider: LLMProvider,
    conn: duckdb.DuckDBPyConnection | None = None,
) -> StateGraph:
    """
    Assemble and compile the LangGraph StateGraph.

    Args:
        provider: The LLM provider instance (Gemini, Ollama, or Mock).
        conn: Optional DuckDB connection override (used in tests).

    Returns:
        A compiled LangGraph graph ready to be invoked.
    """
    graph = StateGraph(PipelineState)

    # ── Register agent nodes ───────────────────────────────────────────────
    graph.add_node("planner",          make_planner_node(provider))
    graph.add_node("data_agent",       make_data_agent_node(provider))
    graph.add_node("validation_agent", make_validation_node(provider, conn))
    graph.add_node("insight_agent",    make_insight_node(provider))
    graph.add_node("report_agent",     make_report_node(provider))

    # ── Define edges ───────────────────────────────────────────────────────
    graph.set_entry_point("planner")
    graph.add_edge("planner", "data_agent")
    graph.add_edge("data_agent", "validation_agent")

    # Conditional routing after validation
    graph.add_conditional_edges(
        "validation_agent",
        _route_validation,
        {
            "insight_agent": "insight_agent",
            "data_agent":    "data_agent",
            END:             END,
        },
    )

    graph.add_edge("insight_agent", "report_agent")
    graph.add_edge("report_agent", END)

    return graph.compile()
