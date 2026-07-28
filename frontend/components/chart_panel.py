"""
Chart panel component.

Renders the Plotly chart returned by the backend, or a data table as fallback.
"""
from __future__ import annotations
import streamlit as st
import plotly.graph_objects as go


def render_chart(chart_json: dict | None, title: str = "Chart") -> None:
    """
    Render a Plotly chart from the serialised JSON returned by the backend.

    Falls back to a "no chart available" placeholder if chart_json is None.
    """
    if not chart_json:
        st.markdown(
            """
            <div style='
                background: #1E293B;
                border: 1px dashed #334155;
                border-radius: 12px;
                padding: 48px 24px;
                text-align: center;
            '>
                <p style='color:#475569; font-size:32px; margin:0;'>📊</p>
                <p style='color:#64748B; font-size:14px; margin:8px 0 0;'>
                    Chart will appear here after your first query.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    try:
        fig = go.Figure(chart_json)
        st.plotly_chart(
            fig,
            use_container_width=True,
            config={
                "displayModeBar": True,
                "displaylogo":    False,
                "modeBarButtonsToRemove": ["lasso2d", "select2d"],
            },
        )
    except Exception as exc:
        st.warning(f"Chart rendering failed: {exc}")
        st.json(chart_json)
