"""
Mock LLM provider for offline demos and unit tests.

Returns deterministic, realistic-looking responses without any API calls.
Useful when:
  - No GEMINI_API_KEY is set (automatic fallback)
  - Running pytest
  - CI/CD environments

The mock detects which agent is calling based on keywords in the prompt
and returns the appropriate JSON shape.
"""
from __future__ import annotations
import json
from app.llm.base import LLMProvider, LLMResponse


class MockProvider(LLMProvider):
    """Deterministic stub LLM — safe for testing and offline demos."""

    @property
    def model_name(self) -> str:
        return "mock-provider-v1"

    def complete(self, prompt: str, system_prompt: str = "") -> LLMResponse:
        return LLMResponse(
            content=(
                "Based on the data, top-performing reps demonstrate consistent "
                "outperformance in Enterprise segment deals, with average deal sizes "
                "2.3x higher than the team median. "
                "**Recommendation**: Focus Q1 pipeline development on Enterprise accounts "
                "in Northeast and West regions where growth momentum is strongest."
            ),
            parsed=None,
            model=self.model_name,
        )

    def complete_json(
        self,
        prompt: str,
        system_prompt: str = "",
        expected_keys: list[str] | None = None,
    ) -> LLMResponse:
        p = prompt.lower()
        keys = {k.lower() for k in (expected_keys or [])}

        # ── Planner Agent ──────────────────────────────────────────────────
        if "intent" in keys or "entities" in keys or "tables_needed" in keys:
            payload = {
                "intent": "top_n_ranking",
                "entities": {
                    "metric": "revenue",
                    "dimension": "rep",
                    "time_filter": "2024-Q4",
                    "limit": 5,
                },
                "chart_type": "bar",
                "chart_title": "Top 5 Sales Reps by Q4 2024 Revenue",
                "requires_join": True,
                "tables_needed": ["fact_sales", "dim_rep"],
            }

        # ── Data / SQL Agent ───────────────────────────────────────────────
        elif "sql" in keys or "explanation" in keys:
            payload = {
                "sql": (
                    "SELECT r.rep_name, SUM(s.revenue) AS total_revenue "
                    "FROM fact_sales s "
                    "JOIN dim_rep r ON s.rep_id = r.rep_id "
                    "WHERE s.quarter = '2024-Q4' "
                    "GROUP BY r.rep_name "
                    "ORDER BY total_revenue DESC "
                    "LIMIT 5"
                ),
                "explanation": (
                    "Joins fact_sales with dim_rep, filters to Q4 2024, "
                    "aggregates revenue per rep, returns top 5."
                ),
            }

        # ── Validation Agent ───────────────────────────────────────────────
        elif "semantic_pass" in keys or "semantic_notes" in keys:
            payload = {
                "semantic_pass": True,
                "semantic_notes": (
                    "Query intent matches plan: top-N ranking by revenue with quarter filter. "
                    "LIMIT clause present. No dangerous operations detected."
                ),
            }

        # ── Insight Agent ──────────────────────────────────────────────────
        elif "key_findings" in keys or "trend" in keys or "confidence" in keys:
            payload = {
                "key_findings": [
                    "Alex Rivera leads with $487K in Q4 2024, 34% above team average.",
                    "Top 5 reps account for 42% of total Q4 revenue.",
                    "Enterprise segment deals dominate top performers' portfolios.",
                ],
                "anomalies": [
                    "Jordan Chen dropped 18% vs Q3 2024 — pipeline health should be reviewed."
                ],
                "trend": "upward",
                "confidence": "high",
            }

        # ── Report Agent ───────────────────────────────────────────────────
        elif "narrative" in keys or "recommendation" in keys or "chart_spec" in keys:
            payload = {
                "narrative": (
                    "Q4 2024 revenue performance was strong. The top 5 reps collectively "
                    "generated $1.8M, with Alex Rivera and Jordan Chen anchoring the Northeast "
                    "region's growth. Enterprise segment deals drove the majority of high-value "
                    "closures, confirming the strategic shift toward upmarket selling."
                ),
                "recommendation": (
                    "1. Replicate Alex Rivera's Enterprise prospecting playbook across mid-tier reps.\n"
                    "2. Investigate Jordan Chen's Q4 pipeline drop before Q1 planning.\n"
                    "3. Prioritise Northeast and West regions for Q1 2025 headcount additions."
                ),
                "chart_spec": {
                    "chart_type": "bar",
                    "x_field": "rep_name",
                    "y_field": "total_revenue",
                    "title": "Top 5 Sales Reps by Q4 2024 Revenue",
                    "orientation": "horizontal",
                    "color_field": None,
                },
            }

        # ── Fallback logic (fallback to prompt keyword matching if expected_keys is empty) ──
        elif "intent" in p or "plan" in p:
            payload = {
                "intent": "top_n_ranking",
                "entities": {"metric": "revenue", "limit": 5},
                "chart_type": "bar",
                "chart_title": "Top Reps",
                "requires_join": False,
                "tables_needed": ["fact_sales"],
            }
        elif "sql" in p or "select" in p:
            payload = {
                "sql": "SELECT * FROM fact_sales LIMIT 5",
                "explanation": "Simple limit query",
            }
        else:
            payload = {"result": "ok", "message": "Mock stub response."}

        content = json.dumps(payload, indent=2)
        return LLMResponse(content=content, parsed=payload, model=self.model_name)
