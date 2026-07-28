"""
FastAPI application entrypoint.

Mounts the query and upload routers, configures CORS for the Streamlit
frontend, and seeds the database on startup.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as query_router
from app.api.upload import router as upload_router
from app.db.connection import get_connection
from app.db.seed import seed

app = FastAPI(
    title="Agentic Commercial Insights Copilot",
    description=(
        "Multi-agent analytics system powered by LangGraph + DuckDB + Gemini. "
        "Ask natural-language questions about sales/CRM data and get back "
        "analysis, charts, and recommendations."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ──────────────────────────────────────────────────────────────────────
# Allow the Streamlit frontend (any origin in dev; tighten for production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(query_router,  prefix="/api", tags=["Query"])
app.include_router(upload_router, prefix="/api", tags=["Upload"])


# ── Lifecycle ─────────────────────────────────────────────────────────────────
@app.on_event("startup")
def on_startup() -> None:
    """Seed the built-in CRM dataset on first run (idempotent)."""
    try:
        conn = get_connection()
        # Only seed if fact_sales doesn't exist yet
        tables = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_name = 'fact_sales'"
        ).fetchall()
        if not tables:
            print("[startup] Seeding built-in CRM dataset…")
            seed(conn)
        else:
            count = conn.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
            print(f"[startup] CRM dataset ready ({count:,} sales rows).")
    except Exception as exc:
        print(f"[startup] Warning: DB seed failed — {exc}")


@app.get("/", tags=["Root"])
def root() -> dict:
    return {
        "service": "Agentic Commercial Insights Copilot",
        "version": "1.0.0",
        "docs":    "/docs",
        "health":  "/api/health",
    }
