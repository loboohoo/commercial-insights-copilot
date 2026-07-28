"""
Planner Agent.

Analyses the user's natural-language query and produces a structured plan:
- Intent (top_n_ranking, trend_analysis, comparison, distribution, churn_analysis, etc.)
- Entities (metric, dimension, time filters, limits)
- Chart type hint
- Which tables are needed

This plan is passed to the Data/SQL Agent so it can generate targeted SQL
without needing to re-parse the original query.
"""
from __future__ import annotations
from app.agents.state import PipelineState, TraceStep
from app.db.schema import get_schema_context_string
from app.llm.base import LLMProvider

SYSTEM_PROMPT = """You are a business intelligence planning expert.
Your job is to analyse a user's business analytics question and produce a
structured query plan that a SQL agent will use to generate DuckDB SQL.

Be precise about intent, entities, and which tables to join.
Supported intents: top_n_ranking, trend_analysis, comparison, distribution,
churn_analysis, correlation, summary_stats, cohort_analysis.
"""

PLAN_PROMPT_TEMPLATE = """
Available database schema:
{schema}

User question: "{question}"

Produce a JSON plan with these exact keys:
- intent (string): one of the supported intents above
- entities (object): extracted entities — include metric, dimension, time_filter,
  limit (if top-N), segment_filter (if mentioned)
- chart_type (string): one of bar, line, scatter, pie, heatmap, table
- chart_title (string): a concise, human-readable chart title
- requires_join (boolean): whether a JOIN is needed
- tables_needed (array of strings): table names from the schema above
- reasoning (string): 1-2 sentences explaining your plan

Respond with JSON only.
"""


def make_planner_node(provider: LLMProvider):
    """Factory — returns a LangGraph node function bound to the given provider."""

    def planner_node(state: PipelineState) -> dict:
        trace = list(state.get("trace", []))

        # ── Step 1: Log start ──────────────────────────────────────────────
        trace.append(TraceStep(
            agent="Planner",
            step="Analysing question",
            content=f'Received: "{state["user_query"]}"',
            status="running",
            metadata={},
        ))

        # ── Step 2: Build prompt ───────────────────────────────────────────
        schema_str = get_schema_context_string(state["active_schema"])
        prompt = PLAN_PROMPT_TEMPLATE.format(
            schema=schema_str,
            question=state["user_query"],
        )

        # ── Step 3: Call LLM ───────────────────────────────────────────────
        try:
            response = provider.complete_json(
                prompt=prompt,
                system_prompt=SYSTEM_PROMPT,
                expected_keys=["intent", "entities", "chart_type", "tables_needed"],
            )
            plan = response.parsed or {}
        except Exception as exc:
            trace.append(TraceStep(
                agent="Planner",
                step="Error",
                content=f"LLM call failed: {exc}",
                status="error",
                metadata={},
            ))
            return {"plan": {}, "trace": trace, "error": str(exc)}

        # ── Step 4: Log success ────────────────────────────────────────────
        trace.append(TraceStep(
            agent="Planner",
            step="Plan ready",
            content=(
                f"Intent: {plan.get('intent', 'unknown')} | "
                f"Tables: {plan.get('tables_needed', [])} | "
                f"Chart: {plan.get('chart_type', 'bar')}"
            ),
            status="success",
            metadata={"plan": plan, "model": response.model},
        ))

        return {"plan": plan, "trace": trace}

    return planner_node
