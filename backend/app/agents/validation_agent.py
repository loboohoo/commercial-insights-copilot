"""
Validation / Guardrail Agent.

TWO-LAYER checking before SQL is executed:

  Layer 1 — Static Schema Check (deterministic, no LLM):
    - Parse SQL with sqlglot to extract referenced tables and columns
    - Cross-reference against the active schema registry
    - Reject if unknown tables or columns are found
    - Reject dangerous statements (DROP, DELETE, UPDATE, INSERT, etc.)

  Layer 2 — Semantic Coherence Check (LLM-assisted):
    - Ask the LLM whether the query's shape matches the plan's intent
    - E.g., if plan says top-5, does the SQL have LIMIT 5?

If Layer 1 rejects, Layer 2 is skipped (no point spending tokens).
If both pass, the SQL is executed against DuckDB.

The validation result is always logged in the trace, pass or fail.
"""
from __future__ import annotations
import re
from typing import Any

import duckdb
import sqlglot
import sqlglot.expressions as exp

from app.agents.state import PipelineState, TraceStep
from app.db.connection import get_connection
from app.llm.base import LLMProvider

# ── Dangerous statement patterns ──────────────────────────────────────────────
_DANGEROUS_KEYWORDS = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|CREATE|ALTER|TRUNCATE|REPLACE|MERGE|EXEC|EXECUTE)\b",
    re.IGNORECASE,
)

SEMANTIC_SYSTEM_PROMPT = """You are a SQL quality-assurance reviewer.
Given a query plan and a SQL statement, determine whether the SQL logically
matches the plan's intent. Be concise and strict.
"""

SEMANTIC_PROMPT_TEMPLATE = """
Query plan:
{plan}

Generated SQL:
{sql}

Does this SQL logically match the plan? Check:
1. Does it query the right tables?
2. Does it aggregate on the right metric?
3. If the plan says top-N, is there a LIMIT clause with the correct N?
4. Is the time filter applied correctly?

Respond with JSON:
{{
  "semantic_pass": true/false,
  "semantic_notes": "<brief explanation>"
}}
"""


def _static_schema_check(
    sql: str,
    schema: dict[str, dict[str, str]],
) -> tuple[bool, list[str]]:
    """
    Parse the SQL and check all referenced tables and columns against the schema.

    Returns (passed: bool, issues: list[str]).
    """
    issues: list[str] = []

    # Quick dangerous-keyword check (belt-and-suspenders)
    if _DANGEROUS_KEYWORDS.search(sql):
        m = _DANGEROUS_KEYWORDS.search(sql)
        return False, [f"Dangerous SQL keyword detected: '{m.group()}'."]

    # Parse with sqlglot (DuckDB dialect)
    try:
        statements = sqlglot.parse(sql, dialect="duckdb")
        if not statements:
            return False, ["SQL could not be parsed."]
        stmt = statements[0]
    except Exception as exc:
        return False, [f"SQL parse error: {exc}"]

    # Ensure it's a SELECT
    if not isinstance(stmt, exp.Select):
        return False, [f"Only SELECT statements are allowed. Got: {type(stmt).__name__}."]

    # Extract referenced table names
    referenced_tables = {
        t.name.lower()
        for t in stmt.find_all(exp.Table)
        if t.name
    }
    known_tables = {t.lower() for t in schema.keys()}

    unknown_tables = referenced_tables - known_tables
    if unknown_tables:
        issues.append(
            f"Unknown table(s): {sorted(unknown_tables)}. "
            f"Available: {sorted(known_tables)}."
        )

    # Extract referenced column names (best-effort — qualified references only)
    # IMPORTANT: also collect SELECT-clause aliases so ORDER BY aliases are not
    # flagged as unknown columns (e.g. `SUM(revenue) AS total_revenue` creates
    # an alias `total_revenue` that appears again in `ORDER BY total_revenue`).
    select_aliases = {
        alias.alias.lower()
        for alias in stmt.find_all(exp.Alias)
        if alias.alias
    }
    referenced_cols = {
        c.name.lower()
        for c in stmt.find_all(exp.Column)
        if c.name and not c.name.startswith("*")
    }
    known_cols = {
        col.lower()
        for cols in schema.values()
        for col in cols.keys()
    }
    # A column is "known" if it exists in the schema OR is a SELECT alias
    known_cols_extended = known_cols | select_aliases
    unknown_cols = referenced_cols - known_cols_extended
    if unknown_cols:
        issues.append(
            f"Unknown column(s): {sorted(unknown_cols)}. "
            f"Verify column names against the schema."
        )

    return len(issues) == 0, issues


def make_validation_node(
    provider: LLMProvider,
    conn: duckdb.DuckDBPyConnection | None = None,
):
    """Factory — returns a LangGraph node function bound to the given provider."""
    if conn is None:
        conn = get_connection()

    def validation_node(state: PipelineState) -> dict:
        import json
        trace     = list(state.get("trace", []))
        sql       = state.get("generated_sql", "").strip()
        schema    = state["active_schema"]
        plan      = state.get("plan", {})
        retry     = state.get("retry_count", 0)

        if not sql:
            trace.append(TraceStep(
                agent="Validator",
                step="No SQL to validate",
                content="Data Agent produced an empty query.",
                status="error",
                metadata={},
            ))
            return {
                "validation_result": {"passed": False, "issues": ["Empty SQL."]},
                "trace": trace,
                "error": "Data Agent produced empty SQL.",
            }

        trace.append(TraceStep(
            agent="Validator",
            step="Layer 1: Static schema check",
            content=f"Validating SQL against {len(schema)} known tables…",
            status="running",
            metadata={},
        ))

        # ── Layer 1: Static schema check ───────────────────────────────────
        static_pass, static_issues = _static_schema_check(sql, schema)

        if not static_pass:
            trace.append(TraceStep(
                agent="Validator",
                step="Layer 1: REJECTED",
                content="\n".join(static_issues),
                status="warning",
                metadata={"issues": static_issues, "retry": retry},
            ))
            return {
                "validation_result": {
                    "passed":  False,
                    "issues":  static_issues,
                    "layer":   "static",
                },
                "retry_count": retry + 1,
                "trace":       trace,
            }

        trace.append(TraceStep(
            agent="Validator",
            step="Layer 1: Passed",
            content="All tables and columns match the schema.",
            status="success",
            metadata={},
        ))

        # ── Layer 2: Semantic coherence check (LLM) ────────────────────────
        trace.append(TraceStep(
            agent="Validator",
            step="Layer 2: Semantic check",
            content="Checking if SQL matches plan intent…",
            status="running",
            metadata={},
        ))
        try:
            sem_response = provider.complete_json(
                prompt=SEMANTIC_PROMPT_TEMPLATE.format(
                    plan=json.dumps(plan, indent=2),
                    sql=sql,
                ),
                system_prompt=SEMANTIC_SYSTEM_PROMPT,
                expected_keys=["semantic_pass", "semantic_notes"],
            )
            sem = sem_response.parsed or {}
            sem_pass  = bool(sem.get("semantic_pass", True))
            sem_notes = sem.get("semantic_notes", "")
        except Exception as exc:
            # If semantic check fails, warn but don't block execution
            sem_pass  = True
            sem_notes = f"Semantic check skipped (LLM error: {exc})"

        if not sem_pass:
            trace.append(TraceStep(
                agent="Validator",
                step="Layer 2: REJECTED",
                content=sem_notes,
                status="warning",
                metadata={"retry": retry},
            ))
            return {
                "validation_result": {
                    "passed":  False,
                    "issues":  [sem_notes],
                    "layer":   "semantic",
                },
                "retry_count": retry + 1,
                "trace":       trace,
            }

        trace.append(TraceStep(
            agent="Validator",
            step="Layer 2: Passed",
            content=sem_notes or "Semantic check passed.",
            status="success",
            metadata={},
        ))

        # ── Execute SQL ────────────────────────────────────────────────────
        trace.append(TraceStep(
            agent="Validator",
            step="Executing SQL",
            content=sql,
            status="running",
            metadata={},
        ))
        try:
            rel      = conn.execute(sql)
            cols     = [d[0] for d in rel.description]
            raw_rows = rel.fetchall()
            rows     = [dict(zip(cols, row)) for row in raw_rows]
        except Exception as exc:
            trace.append(TraceStep(
                agent="Validator",
                step="Execution FAILED",
                content=str(exc),
                status="error",
                metadata={"retry": retry},
            ))
            return {
                "validation_result": {
                    "passed": False,
                    "issues": [f"DuckDB execution error: {exc}"],
                    "layer":  "execution",
                },
                "retry_count": retry + 1,
                "trace":       trace,
            }

        trace.append(TraceStep(
            agent="Validator",
            step="Execution successful",
            content=f"Returned {len(rows)} row(s).",
            status="success",
            metadata={"row_count": len(rows)},
        ))

        return {
            "validation_result": {"passed": True, "issues": [], "layer": "all"},
            "query_result":      rows,
            "retry_count":       retry,
            "trace":             trace,
        }

    return validation_node
