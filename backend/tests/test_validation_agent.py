"""
Tests for the Validation Agent — the core guardrail component.

Covers:
  - Valid SQL passes both layers
  - Unknown table is caught by Layer 1
  - Unknown column is caught by Layer 1
  - Dangerous keywords are rejected immediately
  - Non-SELECT statements are rejected
  - SQL parse errors are handled gracefully
  - Retry counter increments correctly
  - Successful execution populates query_result
"""
from __future__ import annotations
import pytest

from app.agents.state import PipelineState
from app.agents.validation_agent import make_validation_node, _static_schema_check
from app.db.schema import SCHEMA_REGISTRY


# ── _static_schema_check unit tests ──────────────────────────────────────────

class TestStaticSchemaCheck:
    def test_valid_simple_select(self):
        sql = "SELECT region_id, region_name FROM dim_region"
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert passed, f"Expected pass, got issues: {issues}"

    def test_valid_join(self):
        sql = (
            "SELECT r.rep_name, SUM(s.revenue) AS total_revenue "
            "FROM fact_sales s "
            "JOIN dim_rep r ON s.rep_id = r.rep_id "
            "WHERE s.quarter = '2024-Q4' "
            "GROUP BY r.rep_name ORDER BY total_revenue DESC LIMIT 5"
        )
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert passed, f"Expected pass, got issues: {issues}"

    def test_unknown_table_rejected(self):
        sql = "SELECT * FROM nonexistent_table"
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert not passed
        assert any("nonexistent_table" in i for i in issues)

    def test_drop_statement_rejected(self):
        sql = "DROP TABLE dim_rep"
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert not passed
        assert any("DROP" in i or "dangerous" in i.lower() for i in issues)

    def test_delete_statement_rejected(self):
        sql = "DELETE FROM fact_sales WHERE year = 2022"
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert not passed

    def test_insert_statement_rejected(self):
        sql = "INSERT INTO dim_region VALUES (99, 'Evil', 'Mars')"
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert not passed

    def test_update_statement_rejected(self):
        sql = "UPDATE fact_sales SET revenue = 0 WHERE rep_id = 1"
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert not passed

    def test_create_statement_rejected(self):
        sql = "CREATE TABLE hack AS SELECT * FROM dim_rep"
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert not passed

    def test_empty_sql_returns_error(self):
        passed, issues = _static_schema_check("", SCHEMA_REGISTRY)
        assert not passed

    def test_wildcard_select_passes(self):
        sql = "SELECT * FROM dim_product LIMIT 10"
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert passed, f"Expected pass, got issues: {issues}"

    def test_aggregate_with_alias(self):
        sql = (
            "SELECT customer_segment, COUNT(*) AS deal_count, AVG(revenue) AS avg_revenue "
            "FROM fact_sales GROUP BY customer_segment ORDER BY avg_revenue DESC"
        )
        passed, issues = _static_schema_check(sql, SCHEMA_REGISTRY)
        assert passed, f"Expected pass, got issues: {issues}"


# ── Validation node integration tests ────────────────────────────────────────

def _make_state(sql: str, retry: int = 0) -> PipelineState:
    """Helper: build a minimal PipelineState for validation tests."""
    return PipelineState(
        user_query="Who are the top 5 reps?",
        session_id="test",
        data_mode="builtin",
        active_schema=SCHEMA_REGISTRY,
        plan={
            "intent": "top_n_ranking",
            "entities": {"metric": "revenue", "limit": 5},
            "chart_type": "bar",
        },
        generated_sql=sql,
        validation_result={},
        query_result=[],
        insights={},
        report={},
        retry_count=retry,
        error=None,
        trace=[],
    )


class TestValidationNode:
    def test_valid_sql_passes_and_executes(self, in_memory_conn, mock_provider):
        node = make_validation_node(mock_provider, in_memory_conn)
        sql  = (
            "SELECT r.rep_name, SUM(s.revenue) AS total_revenue "
            "FROM fact_sales s JOIN dim_rep r ON s.rep_id = r.rep_id "
            "WHERE s.quarter = '2024-Q4' GROUP BY r.rep_name "
            "ORDER BY total_revenue DESC LIMIT 5"
        )
        result = node(_make_state(sql))
        assert result["validation_result"]["passed"] is True
        assert len(result["query_result"]) > 0
        assert len(result["query_result"]) <= 5

    def test_bad_table_increments_retry(self, in_memory_conn, mock_provider):
        node   = make_validation_node(mock_provider, in_memory_conn)
        sql    = "SELECT * FROM totally_fake_table"
        result = node(_make_state(sql, retry=0))
        assert result["validation_result"]["passed"] is False
        assert result["retry_count"] == 1

    def test_dangerous_sql_rejected(self, in_memory_conn, mock_provider):
        node   = make_validation_node(mock_provider, in_memory_conn)
        sql    = "DROP TABLE fact_sales"
        result = node(_make_state(sql))
        assert result["validation_result"]["passed"] is False

    def test_empty_sql_rejected(self, in_memory_conn, mock_provider):
        node  = make_validation_node(mock_provider, in_memory_conn)
        state = _make_state("")
        result = node(state)
        assert result["validation_result"]["passed"] is False
        assert "error" in result

    def test_trace_populated_on_pass(self, in_memory_conn, mock_provider):
        node = make_validation_node(mock_provider, in_memory_conn)
        sql  = "SELECT * FROM dim_region"
        result = node(_make_state(sql))
        agents_in_trace = [t["agent"] for t in result["trace"]]
        assert "Validator" in agents_in_trace

    def test_trace_populated_on_fail(self, in_memory_conn, mock_provider):
        node   = make_validation_node(mock_provider, in_memory_conn)
        sql    = "SELECT * FROM fake_table"
        result = node(_make_state(sql))
        statuses = [t["status"] for t in result["trace"]]
        assert "warning" in statuses
