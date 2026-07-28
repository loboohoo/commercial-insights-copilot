"""
Report Agent.

The final agent in the pipeline. Takes the plan + insights and produces:
  1. A narrative paragraph (written in the voice of a business analyst)
  2. Concrete, numbered recommendations
  3. A chart specification (chart_type, axes, title) that the chart
     generator uses to produce a Plotly figure from the query results

The chart_spec output is consumed by charts/generator.py server-side.
"""
from __future__ import annotations
import json
from app.agents.state import PipelineState, TraceStep
from app.llm.base import LLMProvider

SYSTEM_PROMPT = """You are a principal business analyst delivering a board-ready
analytics report. Write clearly, specifically, and confidently. Reference numbers
from the data. Avoid generic statements.

Your output is consumed by a Streamlit dashboard — keep formatting clean.
"""

REPORT_PROMPT_TEMPLATE = """
User question: "{question}"

Query plan:
{plan}

Business insights:
{insights}

Sample data (first 10 rows):
{sample_data}

Produce a final analytics report. Respond with JSON:
{{
  "narrative": "<2-3 paragraph business narrative referencing specific numbers>",
  "recommendation": "<3 numbered, actionable recommendations>",
  "chart_spec": {{
    "chart_type": "bar" | "line" | "scatter" | "pie" | "heatmap",
    "x_field": "<column name from results for x-axis>",
    "y_field": "<column name from results for y-axis>",
    "title": "<chart title>",
    "orientation": "vertical" | "horizontal",
    "color_field": "<column for color grouping, or null>"
  }}
}}

The chart_spec x_field and y_field must exactly match column names in the sample data.
"""


def make_report_node(provider: LLMProvider):
    """Factory — returns a LangGraph node function bound to the given provider."""

    def report_node(state: PipelineState) -> dict:
        trace    = list(state.get("trace", []))
        insights = state.get("insights", {})
        plan     = state.get("plan", {})
        rows     = state.get("query_result", [])

        trace.append(TraceStep(
            agent="Report Agent",
            step="Drafting report",
            content="Composing narrative and recommendations…",
            status="running",
            metadata={},
        ))

        prompt = REPORT_PROMPT_TEMPLATE.format(
            question=state["user_query"],
            plan=json.dumps(plan, indent=2),
            insights=json.dumps(insights, indent=2),
            sample_data=json.dumps(rows[:10], indent=2, default=str),
        )

        try:
            response = provider.complete_json(
                prompt=prompt,
                system_prompt=SYSTEM_PROMPT,
                expected_keys=["narrative", "recommendation", "chart_spec"],
            )
            report = response.parsed or {}
        except Exception as exc:
            trace.append(TraceStep(
                agent="Report Agent",
                step="Error",
                content=f"LLM call failed: {exc}",
                status="error",
                metadata={},
            ))
            return {"report": {}, "trace": trace, "error": str(exc)}

        # Fall back to plan's chart_type if Report Agent doesn't supply chart_spec
        if "chart_spec" not in report:
            report["chart_spec"] = {
                "chart_type": plan.get("chart_type", "bar"),
                "x_field":    None,
                "y_field":    None,
                "title":      plan.get("chart_title", "Query Results"),
                "orientation": "vertical",
                "color_field": None,
            }

        trace.append(TraceStep(
            agent="Report Agent",
            step="Report complete",
            content=f"Chart type: {report['chart_spec'].get('chart_type')} | Narrative ready.",
            status="success",
            metadata={"chart_spec": report.get("chart_spec"), "model": response.model},
        ))

        return {"report": report, "trace": trace}

    return report_node
