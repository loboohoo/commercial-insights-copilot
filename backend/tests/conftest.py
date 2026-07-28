"""
Shared pytest fixtures.

Provides:
  - in_memory_conn: a fresh DuckDB in-memory connection seeded with CRM data
  - mock_provider:  a MockProvider instance
  - seeded_conn:    alias for in_memory_conn (convenience)
"""
from __future__ import annotations
import pytest
import duckdb

from app.db.connection import override_connection
from app.db.seed import seed
from app.llm.mock_provider import MockProvider


@pytest.fixture(scope="session")
def in_memory_conn():
    """
    Create an in-memory DuckDB connection seeded with the CRM dataset.
    Shared across all tests in the session for speed.
    """
    conn = duckdb.connect(":memory:")
    seed(conn)
    override_connection(conn)
    yield conn
    conn.close()


@pytest.fixture(scope="session")
def mock_provider():
    """Return a MockProvider instance."""
    return MockProvider()


@pytest.fixture(scope="session")
def seeded_conn(in_memory_conn):
    """Alias for in_memory_conn."""
    return in_memory_conn
