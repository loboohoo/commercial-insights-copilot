"""
DuckDB connection singleton.

All agents and route handlers call `get_connection()` to obtain the shared
DuckDB connection. For tests, `override_connection()` replaces the singleton
with an in-memory database.
"""
import threading
import duckdb
from app.config import settings

_lock = threading.Lock()
_conn: duckdb.DuckDBPyConnection | None = None


def get_connection() -> duckdb.DuckDBPyConnection:
    """Return (and lazily create) the global DuckDB connection."""
    global _conn
    if _conn is None:
        with _lock:
            if _conn is None:  # double-checked locking
                _conn = duckdb.connect(str(settings.db_path))
    return _conn


def override_connection(conn: duckdb.DuckDBPyConnection) -> None:
    """Replace the singleton — used by pytest fixtures."""
    global _conn
    _conn = conn


def close_connection() -> None:
    """Close and reset the singleton."""
    global _conn
    if _conn is not None:
        _conn.close()
        _conn = None
