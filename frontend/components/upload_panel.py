"""
Upload panel component — sidebar file uploader with schema preview.

Handles:
  - Drag-and-drop CSV / Excel upload via st.file_uploader
  - POST to /api/upload to register the file in DuckDB
  - Schema preview (columns + types) in an expander
  - List of active uploaded tables with delete buttons
  - Mode switching: Built-in CRM ↔ Upload My Data
"""
from __future__ import annotations
import httpx
import streamlit as st


def render_upload_panel(backend_url: str) -> tuple[str, str]:
    """
    Render the sidebar upload panel and data-source selector.

    Returns:
        (data_mode, session_id)
        data_mode: "builtin" | "upload"
        session_id: the active browser session ID
    """
    # ── Session ID ─────────────────────────────────────────────────────────
    if "session_id" not in st.session_state:
        import uuid
        st.session_state.session_id = str(uuid.uuid4())[:8]

    session_id = st.session_state.session_id

    # ── Data source selector ───────────────────────────────────────────────
    st.sidebar.markdown("## 📂 Data Source")
    mode_choice = st.sidebar.radio(
        label="Choose data source",
        options=["Built-in CRM Demo", "Upload My Data"],
        index=0,
        label_visibility="collapsed",
    )
    data_mode = "builtin" if mode_choice == "Built-in CRM Demo" else "upload"

    # ── Built-in CRM info ──────────────────────────────────────────────────
    if data_mode == "builtin":
        st.sidebar.markdown(
            """
            <div style='
                background: linear-gradient(135deg, #1E293B, #0F172A);
                border: 1px solid #334155;
                border-radius: 10px;
                padding: 14px;
                margin-top: 10px;
            '>
                <p style='color:#94A3B8; font-size:13px; margin:0;'>
                📊 <strong style='color:#6366F1;'>5 tables</strong> · ~5,000 sales rows<br>
                30 reps · 8 products · 5 regions<br>
                2022–2024 quarterly data
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return data_mode, session_id

    # ── Upload mode ────────────────────────────────────────────────────────
    st.sidebar.markdown("---")
    st.sidebar.markdown("#### Upload Files")

    uploaded_file = st.sidebar.file_uploader(
        label="Drop a CSV or Excel file",
        type=["csv", "xlsx", "xls"],
        help="Each file becomes a named DuckDB table. Upload multiple files to JOIN across them.",
        key="file_uploader",
    )

    if uploaded_file is not None:
        with st.sidebar.status(f"Loading `{uploaded_file.name}`…", expanded=False):
            try:
                resp = httpx.post(
                    f"{backend_url}/api/upload",
                    files={"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)},
                    data={"session_id": session_id},
                    timeout=60.0,
                )
                if resp.status_code == 200:
                    result = resp.json()
                    st.sidebar.success(
                        f"✅ **{result['user_alias']}** loaded "
                        f"({result['row_count']:,} rows)"
                    )
                    # Show schema preview
                    with st.sidebar.expander(f"📋 Schema: `{result['user_alias']}`", expanded=True):
                        for col in result["columns"]:
                            st.markdown(
                                f"<span style='color:#6366F1;font-size:12px;'>"
                                f"**{col['name']}**</span>"
                                f"<span style='color:#64748B;font-size:11px;'> {col['type']}</span>",
                                unsafe_allow_html=True,
                            )
                        if result.get("sample_rows"):
                            st.caption("Sample (first 5 rows):")
                            import pandas as pd
                            st.dataframe(
                                pd.DataFrame(result["sample_rows"]),
                                use_container_width=True,
                                height=160,
                            )
                else:
                    st.sidebar.error(f"Upload failed: {resp.json().get('detail', 'Unknown error')}")
            except Exception as exc:
                st.sidebar.error(f"Connection error: {exc}")

    # ── Active tables list ─────────────────────────────────────────────────
    st.sidebar.markdown("---")
    st.sidebar.markdown("#### Active Tables")
    try:
        resp = httpx.get(
            f"{backend_url}/api/upload/{session_id}",
            timeout=10.0,
        )
        if resp.status_code == 200:
            tables = resp.json().get("tables", [])
            if tables:
                for tbl in tables:
                    col1, col2 = st.sidebar.columns([3, 1])
                    col1.markdown(
                        f"<span style='color:#22D3EE;font-size:13px;'>📄 {tbl['user_alias']}</span>",
                        unsafe_allow_html=True,
                    )
                    if col2.button("✕", key=f"del_{tbl['user_alias']}", help="Remove table"):
                        try:
                            del_resp = httpx.delete(
                                f"{backend_url}/api/upload/{session_id}/{tbl['user_alias']}",
                                timeout=10.0,
                            )
                            if del_resp.status_code == 200:
                                st.rerun()
                        except Exception:
                            pass
            else:
                st.sidebar.caption("No files uploaded yet.")
    except Exception:
        st.sidebar.caption("Could not fetch table list.")

    # ── Tip ───────────────────────────────────────────────────────────────
    st.sidebar.markdown(
        """
        <div style='background:#0F172A;border-radius:8px;padding:10px;margin-top:8px;'>
        <p style='color:#64748B;font-size:11px;margin:0;'>
        💡 Upload multiple files to ask questions that <strong style='color:#94A3B8;'>JOIN</strong> across them.
        </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    return data_mode, session_id
