"""
Data / SQL Agent.

Translates the Planner's structured plan into a valid DuckDB SQL query.
Receives context on:
  - The active schema (built-in CRM or user-uploaded)
  - The plan (intent, entities, tables needed)
  - Any previous validation rejection (on retry, includes the rejection reason)

On retry, the rejection reason from the Validation Agent is injected into
the prompt so the model can correct its mistake.
"""
from __future__ import annotations
import json
from app.agents.state import PipelineState, TraceStep
from app.db.schema import get_schema_context_string
from app.llm.base import LLMProvider

SYSTEM_PROMPT = """You are an expert DuckDB SQL engineer.
Generate precise, correct DuckDB SQL queries based on the provided schema
and query plan. Use only tables and columns that exist in the schema.
Never use DROP, DELETE, UPDATE, INSERT, CREATE, ALTER, or TRUNCATE.
Always use SELECT statements only.
"""

SQL_PROMPT_TEMPLATE = """
Database schema:
{schema}

Query plan:
{plan}

User's original question: "{question}"
{retry_context}

Generate a DuckDB SQL SELECT query that answers the question.
Rules:
- Use only columns and tables listed in the schema above
- Always alias aggregated columns with readable names (e.g. total_revenue, avg_deals)
- For uploaded user data, use the table names exactly as shown in the schema
- Include ORDER BY and LIMIT clauses where the plan specifies top-N
- Do not use subqueries when a simple JOIN suffices

Respond with JSON:
{{
  "sql": "<the complete SQL query>",
  "explanation": "<1-2 sentences explaining what the query does>"
}}
"""


def make_data_agent_node(provider: LLMProvider):
    """Factory — returns a LangGraph node function bound to the given provider."""

    def data_agent_node(state: PipelineState) -> dict:
        trace = list(state.get("trace", []))
        retry = state.get("retry_count", 0)

        # Include rejection reason on retry
        retry_context = ""
        val_result    = state.get("validation_result", {})
        if retry > 0 and val_result:
            reasons = "; ".join(val_result.get("issues", []))
            retry_context = (
                f"\n⚠️  RETRY {retry}: Your previous SQL was rejected.\n"
                f"Reasons: {reasons}\n"
                f"Please fix these issues in the new query.\n"
            )

        trace.append(TraceStep(
            agent="Data Agent",
            step="Generating SQL" if retry == 0 else f"Regenerating SQL (retry {retry})",
            content=f"Plan intent: {state['plan'].get('intent', 'unknown')}",
            status="running",
            metadata={"retry": retry},
        ))

        schema_str = get_schema_context_string(state["active_schema"])

        # For uploaded data, remap table references in the plan
        plan = state.get("plan", {})
        if state.get("data_mode") == "upload":
            upload_tables = list(state["active_schema"].keys())
            plan = {**plan, "tables_needed": upload_tables}

        import json
        prompt = SQL_PROMPT_TEMPLATE.format(
            schema=schema_str,
            plan=json.dumps(plan, indent=2),
            question=state["user_query"],
            retry_context=retry_context,
        )

        try:
            response = provider.complete_json(
                prompt=prompt,
                system_prompt=SYSTEM_PROMPT,
                expected_keys=["sql", "explanation"],
            )
            result = response.parsed or {}
            sql    = result.get("sql", "").strip()
        except Exception as exc:
            trace.append(TraceStep(
                agent="Data Agent",
                step="Error",
                content=f"LLM call failed: {exc}",
                status="error",
                metadata={},
            ))
            return {"generated_sql": "", "trace": trace, "error": str(exc)}

        trace.append(TraceStep(
            agent="Data Agent",
            step="SQL generated",
            content=sql,
            status="success",
            metadata={
                "explanation": result.get("explanation", ""),
                "model": response.model,
            },
        ))

        return {
            "generated_sql": sql,
            "trace":         trace,
            "retry_count":   retry,
        }

    return data_agent_node
