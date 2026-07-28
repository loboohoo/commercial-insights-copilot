"""
Schema registry for the built-in CRM dataset.

Provides:
  - SCHEMA_REGISTRY: static dict used by the Validation Agent for the
    built-in dataset (fast, no DB round-trip).
  - get_schema_context_string(): formats schema as an LLM prompt context block.
"""
from __future__ import annotations
import duckdb
from app.db.connection import get_connection

# ── Static CRM Schema Registry ───────────────────────────────────────────────
# Format: {table_name: {col_name: col_type}}
SCHEMA_REGISTRY: dict[str, dict[str, str]] = {
    "dim_region": {
        "region_id":   "INTEGER",
        "region_name": "VARCHAR",
        "country":     "VARCHAR",
    },
    "dim_product": {
        "product_id":      "INTEGER",
        "product_name":    "VARCHAR",
        "category":        "VARCHAR",   # SaaS | Professional Services | Hardware
        "unit_price":      "DOUBLE",
        "is_subscription": "BOOLEAN",
    },
    "dim_rep": {
        "rep_id":     "INTEGER",
        "rep_name":   "VARCHAR",
        "region_id":  "INTEGER",
        "seniority":  "VARCHAR",   # Junior | Mid | Senior | Principal
        "hire_date":  "DATE",
        "manager_id": "INTEGER",
    },
    "fact_sales": {
        "sale_id":          "INTEGER",
        "rep_id":           "INTEGER",
        "product_id":       "INTEGER",
        "region_id":        "INTEGER",
        "quarter":          "VARCHAR",   # e.g. '2024-Q4'
        "year":             "INTEGER",
        "quarter_num":      "INTEGER",   # 1-4
        "revenue":          "DOUBLE",
        "deals_closed":     "INTEGER",
        "pipeline_value":   "DOUBLE",
        "churn_flag":       "BOOLEAN",
        "customer_segment": "VARCHAR",   # SMB | Mid-Market | Enterprise
        "sale_date":        "DATE",
    },
    "fact_crm_activity": {
        "activity_id":   "INTEGER",
        "rep_id":        "INTEGER",
        "quarter":       "VARCHAR",
        "year":          "INTEGER",
        "quarter_num":   "INTEGER",
        "calls_made":    "INTEGER",
        "emails_sent":   "INTEGER",
        "meetings_held": "INTEGER",
        "demos_given":   "INTEGER",
    },
}


def get_schema_context_string(
    registry: dict[str, dict[str, str]],
    sample_rows: dict[str, list[dict]] | None = None,
) -> str:
    """
    Render a schema registry as a human-readable string for LLM prompt context.
    Optionally includes sample rows per table.
    """
    lines: list[str] = []
    for table, columns in registry.items():
        lines.append(f"Table: {table}")
        for col, dtype in columns.items():
            lines.append(f"  - {col} ({dtype})")
        if sample_rows and table in sample_rows:
            lines.append("  Sample rows (first 3):")
            for row in sample_rows[table][:3]:
                lines.append(f"    {row}")
        lines.append("")
    return "\n".join(lines)
