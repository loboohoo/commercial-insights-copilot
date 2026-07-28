"""
Tests for the CSV/Excel upload handler.

Covers:
  - CSV file ingestion creates a DuckDB table
  - Schema introspection returns correct columns
  - Row count is accurate
  - Sample rows are returned
  - Table naming sanitisation
  - Unsupported file type raises ValueError
  - File too large raises ValueError
  - Dropping a table removes it from registry
  - Session schema returns correct structure
"""
from __future__ import annotations
import io
import pytest
import duckdb

from app.db.upload_handler import (
    ingest_file,
    list_session_tables,
    drop_table,
    get_session_schema,
    _sanitize,
)


# ── Fixture: fresh in-memory DuckDB for upload tests ─────────────────────────

@pytest.fixture
def upload_conn():
    """Fresh in-memory DuckDB — isolated per test."""
    conn = duckdb.connect(":memory:")
    yield conn
    conn.close()


# ── Helper: generate CSV bytes ────────────────────────────────────────────────

def make_csv(rows: list[dict]) -> bytes:
    if not rows:
        return b""
    headers = ",".join(rows[0].keys())
    lines   = [headers]
    for row in rows:
        lines.append(",".join(str(v) for v in row.values()))
    return "\n".join(lines).encode()


SAMPLE_ROWS = [
    {"product": "Widget A", "category": "Electronics", "sales": 1200, "month": "2024-01"},
    {"product": "Widget B", "category": "Electronics", "sales": 980,  "month": "2024-01"},
    {"product": "Gadget X", "category": "Accessories", "sales": 450,  "month": "2024-01"},
    {"product": "Gadget Y", "category": "Accessories", "sales": 620,  "month": "2024-01"},
    {"product": "Tool Z",   "category": "Hardware",    "sales": 3100, "month": "2024-01"},
    {"product": "Tool W",   "category": "Hardware",    "sales": 2750, "month": "2024-01"},
]


# ── _sanitize unit tests ──────────────────────────────────────────────────────

class TestSanitize:
    def test_lowercase_and_spaces(self):
        assert _sanitize("Q4 Sales Report") == "q4_sales_report"

    def test_special_chars(self):
        assert _sanitize("Revenue ($K)") == "revenue_k"

    def test_already_clean(self):
        assert _sanitize("my_table") == "my_table"

    def test_empty_string_fallback(self):
        assert _sanitize("") == "file"

    def test_leading_trailing_underscores(self):
        result = _sanitize("___test___")
        assert not result.startswith("_")
        assert not result.endswith("_")


# ── ingest_file tests ─────────────────────────────────────────────────────────

class TestIngestFile:
    def test_csv_ingestion_creates_table(self, upload_conn):
        csv_bytes = make_csv(SAMPLE_ROWS)
        result = ingest_file(
            session_id="test-session-1",
            filename="sales_data.csv",
            file_bytes=csv_bytes,
            conn=upload_conn,
        )
        assert result["user_alias"] == "sales_data"
        assert result["row_count"] == len(SAMPLE_ROWS)

    def test_schema_has_correct_columns(self, upload_conn):
        csv_bytes = make_csv(SAMPLE_ROWS)
        result = ingest_file(
            session_id="test-session-2",
            filename="products.csv",
            file_bytes=csv_bytes,
            conn=upload_conn,
        )
        col_names = [c["name"] for c in result["columns"]]
        assert "product" in col_names
        assert "sales" in col_names
        assert "category" in col_names

    def test_sample_rows_returned(self, upload_conn):
        csv_bytes = make_csv(SAMPLE_ROWS)
        result = ingest_file(
            session_id="test-session-3",
            filename="data.csv",
            file_bytes=csv_bytes,
            conn=upload_conn,
        )
        assert len(result["sample_rows"]) <= 5
        assert len(result["sample_rows"]) > 0

    def test_unsupported_extension_raises(self, upload_conn):
        with pytest.raises(ValueError, match="Unsupported"):
            ingest_file(
                session_id="test-session-4",
                filename="data.json",
                file_bytes=b'{"key": "value"}',
                conn=upload_conn,
            )

    def test_file_too_large_raises(self, upload_conn, monkeypatch):
        from app import config
        monkeypatch.setattr(config.settings, "max_upload_bytes", 10)
        csv_bytes = make_csv(SAMPLE_ROWS)  # definitely > 10 bytes
        with pytest.raises(ValueError, match="too large"):
            ingest_file(
                session_id="test-session-5",
                filename="big.csv",
                file_bytes=csv_bytes,
                conn=upload_conn,
            )

    def test_session_registry_updated(self, upload_conn):
        csv_bytes = make_csv(SAMPLE_ROWS)
        ingest_file(
            session_id="test-session-6",
            filename="registry_test.csv",
            file_bytes=csv_bytes,
            conn=upload_conn,
        )
        tables = list_session_tables("test-session-6")
        aliases = [t["user_alias"] for t in tables]
        assert "registry_test" in aliases


# ── drop_table tests ──────────────────────────────────────────────────────────

class TestDropTable:
    def test_drop_existing_table(self, upload_conn):
        csv_bytes = make_csv(SAMPLE_ROWS)
        ingest_file(
            session_id="drop-session-1",
            filename="to_drop.csv",
            file_bytes=csv_bytes,
            conn=upload_conn,
        )
        success = drop_table("drop-session-1", "to_drop", upload_conn)
        assert success is True
        remaining = list_session_tables("drop-session-1")
        assert all(t["user_alias"] != "to_drop" for t in remaining)

    def test_drop_nonexistent_table_returns_false(self, upload_conn):
        result = drop_table("ghost-session", "ghost_table", upload_conn)
        assert result is False


# ── get_session_schema tests ──────────────────────────────────────────────────

class TestGetSessionSchema:
    def test_schema_matches_registry_shape(self, upload_conn):
        csv_bytes = make_csv(SAMPLE_ROWS)
        ingest_file(
            session_id="schema-session-1",
            filename="schema_check.csv",
            file_bytes=csv_bytes,
            conn=upload_conn,
        )
        schema = get_session_schema("schema-session-1", upload_conn)
        assert "schema_check" in schema
        assert isinstance(schema["schema_check"], dict)
        # Values should be type strings
        for col_type in schema["schema_check"].values():
            assert isinstance(col_type, str)
