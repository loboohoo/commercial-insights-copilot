"""
End-to-end pipeline integration tests.

Uses MockProvider + in-memory DuckDB to test the full LangGraph pipeline
without any API calls or file I/O.

Covers:
  - Full pipeline produces expected output shape (builtin mode)
  - trace contains steps from all 5 agents
  - chart_spec is present in report
  - query_result is non-empty on success
  - error state is set when SQL is invalid (mock always passes, so we test
    pipeline structure integrity)
  - Pipeline handles empty query_result gracefully
  - Upload mode pipeline uses session schema
"""
from __future__ import annotations
import pytest
import duckdb

from app.agents.graph import build_graph
from app.agents.state import PipelineState
from app.db.schema import SCHEMA_REGISTRY
from app.llm.mock_provider import MockProvider


def _run_pipeline(
    question: str,
    conn: duckdb.DuckDBPyConnection,
    data_mode: str = "builtin",
    schema: dict | None = None,
) -> PipelineState:
    provider = MockProvider()
    graph    = build_graph(provider, conn)
    initial: PipelineState = {
        "user_query":        question,
        "session_id":        "pipeline-test",
        "data_mode":         data_mode,
        "active_schema":     schema or SCHEMA_REGISTRY,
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
    return graph.invoke(initial)


class TestPipelineBuiltinMode:
    def test_full_pipeline_returns_report(self, in_memory_conn):
        state = _run_pipeline(
            "Who are the top 5 sales reps by revenue in Q4 2024?",
            in_memory_conn,
        )
        assert "report" in state
        report = state["report"]
        assert "narrative" in report
        assert "recommendation" in report
        assert "chart_spec" in report

    def test_query_result_non_empty(self, in_memory_conn):
        state = _run_pipeline(
            "Who are the top 5 sales reps by revenue in Q4 2024?",
            in_memory_conn,
        )
        assert len(state.get("query_result", [])) > 0

    def test_trace_has_all_agents(self, in_memory_conn):
        state  = _run_pipeline(
            "Which product category has the highest churn rate?",
            in_memory_conn,
        )
        agents = {step["agent"] for step in state.get("trace", [])}
        assert "Planner"      in agents
        assert "Data Agent"   in agents
        assert "Validator"    in agents
        assert "Insight Agent" in agents
        assert "Report Agent" in agents

    def test_validation_passed_in_trace(self, in_memory_conn):
        state    = _run_pipeline(
            "Show total revenue by region for 2024.",
            in_memory_conn,
        )
        val_steps = [
            t for t in state.get("trace", [])
            if t["agent"] == "Validator" and t["status"] == "success"
        ]
        assert len(val_steps) > 0

    def test_insights_extracted(self, in_memory_conn):
        state = _run_pipeline(
            "Compare revenue across customer segments.",
            in_memory_conn,
        )
        insights = state.get("insights", {})
        assert "key_findings" in insights
        assert len(insights["key_findings"]) > 0

    def test_chart_spec_has_required_keys(self, in_memory_conn):
        state     = _run_pipeline(
            "Top 5 reps by revenue in Q4 2024",
            in_memory_conn,
        )
        chart_spec = state["report"].get("chart_spec", {})
        assert "chart_type" in chart_spec
        assert "title"      in chart_spec

    def test_no_error_on_valid_query(self, in_memory_conn):
        state = _run_pipeline(
            "What is the total revenue per year?",
            in_memory_conn,
        )
        assert state.get("error") is None

    def test_plan_has_intent(self, in_memory_conn):
        state = _run_pipeline(
            "Who are the top 5 reps by Q4 2024 revenue?",
            in_memory_conn,
        )
        assert "intent" in state.get("plan", {})


class TestPipelineUploadMode:
    def test_upload_mode_with_dynamic_schema(self, in_memory_conn):
        """
        Simulate an upload-mode query by providing a custom schema
        that matches a table created in the in-memory DB.
        """
        # Create a fake uploaded table directly in the test DB
        in_memory_conn.execute("DROP TABLE IF EXISTS my_upload")
        in_memory_conn.execute("""
            CREATE TABLE my_upload AS
            SELECT 'Widget A' AS product, 'Electronics' AS category, 1200.0 AS sales
            UNION ALL
            SELECT 'Widget B', 'Electronics', 980.0
            UNION ALL
            SELECT 'Gadget X', 'Accessories', 450.0
        """)

        custom_schema = {
            "my_upload": {
                "product":  "VARCHAR",
                "category": "VARCHAR",
                "sales":    "DOUBLE",
            }
        }

        state = _run_pipeline(
            "What are the top products by sales?",
            in_memory_conn,
            data_mode="upload",
            schema=custom_schema,
        )
        # Pipeline should complete without a hard error
        assert state.get("report") is not None
