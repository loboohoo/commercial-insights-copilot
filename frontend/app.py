"""
Agentic Commercial Insights Copilot — Streamlit Frontend

Layout:
  Sidebar  │  Chat Panel  │  Chart Panel  │  Agent Trace Panel
           │              │               │
  📂 Data  │  💬 Question │  📊 Plotly    │  🔍 Planner ✓
  Source   │  & Narrative │  Chart        │     SQL Agent ✓
  + Upload │              │               │     Validator ✓
           │              │               │     Insight ✓
           │              │               │     Report ✓
"""
from __future__ import annotations
import os

import httpx
import streamlit as st

from components.chat import (
    add_assistant_message,
    add_user_message,
    clear_chat,
    render_chat,
)
from components.chart_panel import render_chart
from components.trace_panel import render_trace
from components.upload_panel import render_upload_panel

# ── Configuration ─────────────────────────────────────────────────────────────
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Commercial Insights Copilot",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Global CSS ────────────────────────────────────────────────────────────────
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

    /* ── Base ── */
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }
    .stApp {
        background: #0A0F1E;
        color: #E2E8F0;
    }

    /* ── Sidebar ── */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0F172A 0%, #0A0F1E 100%);
        border-right: 1px solid #1E293B;
    }
    [data-testid="stSidebar"] .stRadio label {
        color: #94A3B8 !important;
        font-size: 14px;
    }

    /* ── Column headers ── */
    .panel-header {
        background: linear-gradient(90deg, #1E293B, #0F172A);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 12px 18px;
        margin-bottom: 16px;
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .panel-header h3 {
        color: #E2E8F0;
        font-size: 15px;
        font-weight: 600;
        margin: 0;
    }
    .panel-header .badge {
        background: #1E3A5F;
        color: #60A5FA;
        font-size: 11px;
        padding: 2px 8px;
        border-radius: 12px;
        font-weight: 500;
    }

    /* ── Hero header ── */
    .hero {
        background: linear-gradient(135deg, #1E293B 0%, #0F172A 50%, #1a1040 100%);
        border: 1px solid #334155;
        border-radius: 16px;
        padding: 20px 28px;
        margin-bottom: 20px;
    }
    .hero h1 {
        font-size: 24px;
        font-weight: 700;
        background: linear-gradient(90deg, #6366F1, #22D3EE);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0 0 4px;
    }
    .hero p {
        color: #64748B;
        font-size: 13px;
        margin: 0;
    }
    .hero .badges { margin-top: 10px; display: flex; gap: 8px; flex-wrap: wrap; }
    .hero .badge {
        background: #1E293B;
        border: 1px solid #334155;
        color: #94A3B8;
        font-size: 11px;
        padding: 3px 10px;
        border-radius: 20px;
    }

    /* ── Chat messages ── */
    [data-testid="stChatMessage"] {
        background: #1E293B;
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 12px 16px;
        margin-bottom: 10px;
    }
    .stChatInput textarea {
        background: #1E293B !important;
        border: 1px solid #334155 !important;
        border-radius: 12px !important;
        color: #E2E8F0 !important;
        font-family: 'Inter', sans-serif !important;
    }

    /* ── Buttons ── */
    .stButton button {
        background: #1E293B;
        border: 1px solid #334155;
        border-radius: 8px;
        color: #94A3B8;
        font-size: 12px;
        transition: all 0.2s ease;
    }
    .stButton button:hover {
        border-color: #6366F1;
        color: #6366F1;
        transform: translateY(-1px);
    }

    /* ── Expanders ── */
    .streamlit-expanderHeader {
        background: #1E293B !important;
        border-radius: 8px !important;
        color: #94A3B8 !important;
    }

    /* ── Status messages ── */
    .stSuccess { background: rgba(16,185,129,0.1); border-color: #10B981; }
    .stError   { background: rgba(244,63,94,0.1);  border-color: #F43F5E; }
    .stWarning { background: rgba(245,158,11,0.1); border-color: #F59E0B; }

    /* ── Plotly chart container ── */
    .js-plotly-plot { border-radius: 12px; }

    /* ── Divider ── */
    hr { border-color: #1E293B; }

    /* ── Column separators ── */
    [data-testid="column"] {
        padding: 0 8px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(
        """
        <div style='text-align:center;padding:16px 0 8px;'>
            <span style='font-size:36px;'>🤖</span>
            <h2 style='color:#6366F1;font-size:16px;font-weight:700;margin:8px 0 4px;'>
                Insights Copilot
            </h2>
            <p style='color:#475569;font-size:11px;margin:0;'>
                LangGraph · DuckDB · Gemini
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.divider()

    data_mode, session_id = render_upload_panel(BACKEND_URL)

    st.divider()
    if st.button("🗑️ Clear Chat", use_container_width=True):
        clear_chat()
        st.session_state.last_response = None
        st.rerun()

    # Backend status
    st.divider()
    try:
        health = httpx.get(f"{BACKEND_URL}/api/health", timeout=5.0).json()
        status_color = "#10B981" if health.get("status") == "ok" else "#F43F5E"
        st.markdown(
            f"<div style='text-align:center;'>"
            f"<span style='color:{status_color};font-size:11px;'>● Backend connected</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
    except Exception:
        st.markdown(
            "<div style='text-align:center;'>"
            "<span style='color:#F43F5E;font-size:11px;'>● Backend offline</span>"
            "</div>",
            unsafe_allow_html=True,
        )


# ── Main area ─────────────────────────────────────────────────────────────────

# Hero header
mode_label = "📁 Upload Mode" if data_mode == "upload" else "🏢 Built-in CRM"
st.markdown(
    f"""
    <div class='hero'>
        <h1>Agentic Commercial Insights Copilot</h1>
        <p>Multi-agent analytics powered by LangGraph · DuckDB · Gemini API</p>
        <div class='badges'>
            <span class='badge'>🧠 Planner</span>
            <span class='badge'>🔍 SQL Agent</span>
            <span class='badge'>🛡️ Validator</span>
            <span class='badge'>💡 Insight Agent</span>
            <span class='badge'>📝 Report Agent</span>
            <span class='badge'>{mode_label}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Three-column layout
col_chat, col_chart, col_trace = st.columns([2, 2, 1.5], gap="medium")

# ── Initialise last response ──────────────────────────────────────────────────
if "last_response" not in st.session_state:
    st.session_state.last_response = None

# ── Chat column ───────────────────────────────────────────────────────────────
with col_chat:
    st.markdown(
        "<div class='panel-header'>"
        "<span>💬</span><h3>Chat</h3>"
        f"<span class='badge'>{mode_label}</span>"
        "</div>",
        unsafe_allow_html=True,
    )

    user_question = render_chat(data_mode)

    if user_question:
        add_user_message(user_question)

        with st.spinner("🤖 Agents working…"):
            try:
                resp = httpx.post(
                    f"{BACKEND_URL}/api/query",
                    json={
                        "question":   user_question,
                        "session_id": session_id,
                        "data_mode":  data_mode,
                    },
                    timeout=120.0,
                )
                if resp.status_code == 200:
                    response_data = resp.json()
                    st.session_state.last_response = response_data
                    add_assistant_message(response_data)
                else:
                    err_detail = resp.json().get("detail", "Unknown error")
                    st.error(f"API error {resp.status_code}: {err_detail}")
            except httpx.ConnectError:
                st.error(
                    "🔌 Cannot connect to the backend. "
                    "Is the FastAPI server running on port 8000?"
                )
            except Exception as exc:
                st.error(f"Unexpected error: {exc}")

        st.rerun()

# ── Chart column ──────────────────────────────────────────────────────────────
with col_chart:
    st.markdown(
        "<div class='panel-header'><span>📊</span><h3>Chart</h3></div>",
        unsafe_allow_html=True,
    )
    last = st.session_state.last_response
    chart_data = last.get("chart") if last else None
    render_chart(chart_data)

    # Show raw data table in expander
    if last and last.get("report"):
        query_result_rows = []
        # We don't expose query_result directly in the API response —
        # but we can reconstruct from chart spec + report context
        report = last.get("report", {})
        if report.get("narrative"):
            with st.expander("📋 Report Details", expanded=False):
                st.markdown(f"**Narrative**")
                st.markdown(report.get("narrative", ""))
                if report.get("recommendation"):
                    st.markdown("**Recommendations**")
                    st.markdown(report.get("recommendation", ""))

# ── Trace column ──────────────────────────────────────────────────────────────
with col_trace:
    st.markdown(
        "<div class='panel-header'><span>🔍</span><h3>Agent Trace</h3></div>",
        unsafe_allow_html=True,
    )
    trace_data = last.get("trace", []) if last else []
    render_trace(trace_data)

    if last:
        elapsed = last.get("elapsed_ms", 0)
        error   = last.get("error")
        st.caption(f"⏱ {elapsed:,}ms total")
        if error:
            st.error(f"Pipeline error: {error}")
