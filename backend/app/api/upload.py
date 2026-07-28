"""
File upload API endpoints.

POST   /api/upload                         — ingest a CSV or Excel file
GET    /api/upload/{session_id}            — list all tables for a session
DELETE /api/upload/{session_id}/{alias}    — remove a specific table
"""
from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from app.db.upload_handler import (
    cleanup_expired_sessions,
    drop_table,
    ingest_file,
    list_session_tables,
)

router = APIRouter()

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


# ── Response models ───────────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    user_alias:  str
    columns:     list[dict]
    row_count:   int
    sample_rows: list[dict]
    message:     str


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/upload", response_model=UploadResponse)
async def upload_file(
    file:       UploadFile = File(...),
    session_id: str        = Form(default="default"),
) -> UploadResponse:
    """
    Upload a CSV or Excel file and register it as a DuckDB table.

    The returned `user_alias` is the name to use in SQL queries and
    subsequent API calls.
    """
    filename = file.filename or "upload"
    ext      = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}",
        )

    file_bytes = await file.read()

    try:
        result = ingest_file(
            session_id=session_id,
            filename=filename,
            file_bytes=file_bytes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}")

    # Opportunistically clean up expired sessions (lazy cleanup)
    try:
        cleanup_expired_sessions()
    except Exception:
        pass

    return UploadResponse(
        user_alias=result["user_alias"],
        columns=result["columns"],
        row_count=result["row_count"],
        sample_rows=result["sample_rows"],
        message=(
            f"Successfully loaded '{filename}' as table '{result['user_alias']}' "
            f"({result['row_count']:,} rows, {len(result['columns'])} columns)."
        ),
    )


@router.get("/upload/{session_id}")
def list_uploads(session_id: str) -> dict:
    """List all uploaded tables for a session."""
    tables = list_session_tables(session_id)
    return {"session_id": session_id, "tables": tables}


@router.delete("/upload/{session_id}/{alias}")
def delete_upload(session_id: str, alias: str) -> dict:
    """Remove a specific uploaded table from DuckDB."""
    success = drop_table(session_id=session_id, user_alias=alias)
    if not success:
        raise HTTPException(
            status_code=404,
            detail=f"Table '{alias}' not found in session '{session_id}'.",
        )
    return {"message": f"Table '{alias}' removed successfully."}
