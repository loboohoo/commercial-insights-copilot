"""
Insight Agent.

Analyses the raw query results and extracts key business findings:
  - Key findings (top observations from the data)
  - Anomalies (unexpected values, drops, spikes)
  - Trend direction
  - Confidence level

The insight output feeds directly into the Report Agent.
"""
from __future__ import annotations
import json
from app.agents.state import PipelineState, TraceStep
from app.llm.base import LLMProvider

SYSTEM_PROMPT = """You are a senior business analyst specialising in sales
performance and CRM analytics. Your role is to extract key insights from
query results and highlight what matters most to a sales leader.

Be specific: reference actual numbers from the data.
Be concise: 3-5 key findings maximum.
Be honest: call out anomalies or data quality issues if you spot them.
"""

INSIGHT_PROMPT_TEMPLATE = """
User question: "{question}"

Query plan:
{plan}

Query results ({row_count} rows):
{results}

Extract business insights. Respond with JSON:
{{
  "key_findings": [
    "<specific finding with a real number from the data>",
    ...
  ],
  "anomalies": [
    "<anything unexpected or worth flagging>",
    ...
  ],
  "trend": "upward" | "downward" | "flat" | "mixed",
  "confidence": "high" | "medium" | "low",
  "summary": "<one-sentence executive summary>"
}}
"""

MAX_ROWS_IN_PROMPT = 50  # Cap to avoid exceeding context limits


def make_insight_node(provider: LLMProvider):
    """Factory — returns a LangGraph node function bound to the given provider."""

    def insight_node(state: PipelineState) -> dict:
        trace  = list(state.get("trace", []))
        rows   = state.get("query_result", [])
        plan   = state.get("plan", {})

        trace.append(TraceStep(
            agent="Insight Agent",
            step="Analysing results",
            content=f"Processing {len(rows)} rows of query output…",
            status="running",
            metadata={},
        ))

        # Truncate rows for prompt to avoid token limit issues
        display_rows = rows[:MAX_ROWS_IN_PROMPT]
        truncated    = len(rows) > MAX_ROWS_IN_PROMPT

        prompt = INSIGHT_PROMPT_TEMPLATE.format(
            question=state["user_query"],
            plan=json.dumps(plan, indent=2),
            row_count=len(rows),
            results=json.dumps(display_rows, indent=2, default=str) + (
                f"\n... ({len(rows) - MAX_ROWS_IN_PROMPT} more rows truncated)" if truncated else ""
            ),
        )

        try:
            response = provider.complete_json(
                prompt=prompt,
                system_prompt=SYSTEM_PROMPT,
                expected_keys=["key_findings", "trend", "confidence"],
            )
            insights = response.parsed or {}
        except Exception as exc:
            trace.append(TraceStep(
                agent="Insight Agent",
                step="Error",
                content=f"LLM call failed: {exc}",
                status="error",
                metadata={},
            ))
            return {"insights": {}, "trace": trace, "error": str(exc)}

        findings_preview = "; ".join(
            insights.get("key_findings", [])[:2]
        )
        trace.append(TraceStep(
            agent="Insight Agent",
            step="Insights extracted",
            content=(
                f"Trend: {insights.get('trend', 'unknown')} | "
                f"Confidence: {insights.get('confidence', 'unknown')} | "
                f"{findings_preview}"
            ),
            status="success",
            metadata={"insights": insights, "model": response.model},
        ))

        return {"insights": insights, "trace": trace}

    return insight_node
