"""
CSV / Excel upload handler.

Loads user-uploaded files into DuckDB as session-scoped tables and handles
schema introspection and session cleanup.

Table naming convention (internal DuckDB name):
    upload_{sanitized_session_id}_{sanitized_file_stem}

The user-facing alias is just the sanitized file stem (e.g. "q4_sales_report").
This alias is what appears in generated SQL and schema previews.
"""
from __future__ import annotations
import re
import shutil
import time
from pathlib import Path
from typing import Any

import duckdb

from app.config import settings
from app.db.connection import get_connection

# In-memory registries (reset on process restart — fine for a demo)
# session_id -> {user_alias: internal_table_name}
_session_registry: dict[str, dict[str, str]] = {}
# session_id -> last_access epoch timestamp
_session_last_access: dict[str, float] = {}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sanitize(name: str) -> str:
    """Convert an arbitrary string to a safe SQL identifier fragment."""
    name = name.lower().strip()
    name = re.sub(r"[^a-z0-9]+", "_", name)
    return name.strip("_") or "file"


def _session_prefix(session_id: str) -> str:
    return f"upload_{_sanitize(session_id)}_"


def _internal_name(session_id: str, user_alias: str) -> str:
    return f"{_session_prefix(session_id)}{user_alias}"


# ── Public API ────────────────────────────────────────────────────────────────

def ingest_file(
    session_id: str,
    filename: str,
    file_bytes: bytes,
    conn: duckdb.DuckDBPyConnection | None = None,
) -> dict[str, Any]:
    """
    Persist an uploaded file to disk and register it as a DuckDB table.

    Returns a dict with: user_alias, internal_name, columns, row_count,
    sample_rows.
    """
    if conn is None:
        conn = get_connection()

    if len(file_bytes) > settings.max_upload_bytes:
        raise ValueError(
            f"File too large ({len(file_bytes):,} bytes). "
            f"Maximum allowed: {settings.max_upload_bytes:,} bytes."
        )

    # Save file to disk
    session_dir = settings.upload_dir / session_id
    session_dir.mkdir(parents=True, exist_ok=True)
    file_path = session_dir / filename
    file_path.write_bytes(file_bytes)

    stem       = Path(filename).stem
    user_alias = _sanitize(stem) or "uploaded_file"
    int_name   = _internal_name(session_id, user_alias)
    ext        = Path(filename).suffix.lower()

    # Register in DuckDB
    conn.execute(f"DROP TABLE IF EXISTS {int_name}")
    if ext == ".csv":
        conn.execute(
            f"CREATE TABLE {int_name} AS "
            f"SELECT * FROM read_csv_auto('{file_path}', header=true, sample_size=-1)"
        )
    elif ext in (".xlsx", ".xls"):
        conn.execute(
            f"CREATE TABLE {int_name} AS "
            f"SELECT * FROM read_excel('{file_path}')"
        )
    else:
        raise ValueError(f"Unsupported file extension: {ext}. Use .csv, .xlsx, or .xls.")

    # Introspect schema
    col_rows = conn.execute(
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = ?
        ORDER BY ordinal_position
        """,
        [int_name],
    ).fetchall()
    columns = [{"name": r[0], "type": r[1]} for r in col_rows]
    col_names = [c["name"] for c in columns]

    row_count = conn.execute(f"SELECT COUNT(*) FROM {int_name}").fetchone()[0]
    sample_rows = [
        dict(zip(col_names, row))
        for row in conn.execute(f"SELECT * FROM {int_name} LIMIT 5").fetchall()
    ]

    # Update in-memory registry
    _session_registry.setdefault(session_id, {})[user_alias] = int_name
    _session_last_access[session_id] = time.time()

    return {
        "user_alias":    user_alias,
        "internal_name": int_name,
        "columns":       columns,
        "row_count":     row_count,
        "sample_rows":   sample_rows,
    }


def list_session_tables(session_id: str) -> list[dict[str, str]]:
    """List all user-uploaded tables registered for a session."""
    reg = _session_registry.get(session_id, {})
    return [{"user_alias": a, "internal_name": n} for a, n in reg.items()]


def drop_table(
    session_id: str,
    user_alias: str,
    conn: duckdb.DuckDBPyConnection | None = None,
) -> bool:
    """Drop a specific session table from DuckDB. Returns True if found."""
    if conn is None:
        conn = get_connection()
    reg = _session_registry.get(session_id, {})
    if user_alias not in reg:
        return False
    conn.execute(f"DROP TABLE IF EXISTS {reg.pop(user_alias)}")
    return True


def get_session_schema(
    session_id: str,
    conn: duckdb.DuckDBPyConnection | None = None,
) -> dict[str, dict[str, str]]:
    """
    Return {user_alias: {col_name: col_type}} for all session tables.
    Matches the shape of SCHEMA_REGISTRY for downstream agent compatibility.
    """
    if conn is None:
        conn = get_connection()
    reg = _session_registry.get(session_id, {})
    result: dict[str, dict[str, str]] = {}
    for user_alias, int_name in reg.items():
        rows = conn.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name = ?
            ORDER BY ordinal_position
            """,
            [int_name],
        ).fetchall()
        result[user_alias] = {r[0]: r[1] for r in rows}
    _session_last_access[session_id] = time.time()
    return result


def cleanup_expired_sessions(conn: duckdb.DuckDBPyConnection | None = None) -> int:
    """Purge tables and files for expired sessions. Returns count cleaned."""
    if conn is None:
        conn = get_connection()
    now = time.time()
    expired = [
        sid for sid, ts in _session_last_access.items()
        if now - ts > settings.upload_ttl_seconds
    ]
    for sid in expired:
        for alias in list(_session_registry.get(sid, {}).keys()):
            drop_table(sid, alias, conn)
        _session_registry.pop(sid, None)
        _session_last_access.pop(sid, None)
        session_dir = settings.upload_dir / sid
        if session_dir.exists():
            shutil.rmtree(session_dir, ignore_errors=True)
    return len(expired)
