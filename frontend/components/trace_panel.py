"""
Agent Reasoning Trace panel component.

Displays each agent's steps as an expandable, colour-coded timeline.
This is the explainability panel — a core requirement of the project.

Status colours:
  success → green
  running → blue
  warning → amber
  error   → red
"""
from __future__ import annotations
import streamlit as st

# Status → (icon, CSS colour)
STATUS_STYLE = {
    "success": ("✅", "#10B981"),
    "running": ("🔄", "#6366F1"),
    "warning": ("⚠️",  "#F59E0B"),
    "error":   ("❌", "#F43F5E"),
}

AGENT_ICONS = {
    "Planner":      "🧠",
    "Data Agent":   "🔍",
    "Validator":    "🛡️",
    "Insight Agent": "💡",
    "Report Agent": "📝",
}


def render_trace(trace: list[dict]) -> None:
    """
    Render the agent reasoning trace as a styled timeline.

    Args:
        trace: List of TraceStep dicts from the pipeline response.
    """
    if not trace:
        st.markdown(
            """
            <div style='
                background: #1E293B;
                border: 1px dashed #334155;
                border-radius: 12px;
                padding: 48px 24px;
                text-align: center;
            '>
                <p style='color:#475569; font-size:28px; margin:0;'>🔍</p>
                <p style='color:#64748B; font-size:13px; margin:8px 0 0;'>
                    Agent reasoning steps will appear here.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    # Group steps by agent
    agents_seen: list[str] = []
    grouped: dict[str, list[dict]] = {}
    for step in trace:
        agent = step.get("agent", "Unknown")
        if agent not in grouped:
            agents_seen.append(agent)
            grouped[agent] = []
        grouped[agent].append(step)

    # Agent summary bar
    agent_pills = "".join(
        f"<span style='background:#1E293B;border:1px solid #334155;"
        f"border-radius:20px;padding:3px 10px;margin:2px;font-size:12px;"
        f"color:#94A3B8;'>{AGENT_ICONS.get(a,'')} {a}</span>"
        for a in agents_seen
    )
    st.markdown(
        f"<div style='margin-bottom:12px;'>{agent_pills}</div>",
        unsafe_allow_html=True,
    )

    # Render each agent's steps in an expander
    for agent in agents_seen:
        steps      = grouped[agent]
        icon       = AGENT_ICONS.get(agent, "🤖")
        last_status = steps[-1].get("status", "success")
        status_icon, status_color = STATUS_STYLE.get(last_status, ("✅", "#10B981"))

        with st.expander(
            f"{icon} **{agent}**  {status_icon}",
            expanded=(last_status in ("error", "warning")),
        ):
            for step in steps:
                _render_step(step)


def _render_step(step: dict) -> None:
    """Render a single trace step as a styled card."""
    status      = step.get("status", "success")
    icon, color = STATUS_STYLE.get(status, ("✅", "#10B981"))
    step_name   = step.get("step", "")
    content     = step.get("content", "")
    metadata    = step.get("metadata", {})

    st.markdown(
        f"""
        <div style='
            background: #0F172A;
            border-left: 3px solid {color};
            border-radius: 0 8px 8px 0;
            padding: 10px 14px;
            margin-bottom: 8px;
        '>
            <div style='display:flex;align-items:center;gap:8px;margin-bottom:4px;'>
                <span style='font-size:14px;'>{icon}</span>
                <span style='color:#E2E8F0;font-size:13px;font-weight:600;'>{step_name}</span>
            </div>
            <pre style='
                color:#94A3B8;
                font-size:12px;
                white-space:pre-wrap;
                word-break:break-word;
                margin:0;
                font-family:\"JetBrains Mono\",monospace;
            '>{content}</pre>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Show expandable metadata (SQL, model name, etc.)
    if metadata and any(k not in ("retry",) for k in metadata):
        _render_metadata(metadata, step_name)


def _render_metadata(metadata: dict, step_name: str) -> None:
    """Render non-trivial metadata fields as collapsible detail."""
    # Show SQL prominently
    if "plan" in metadata:
        with st.expander("📋 Plan JSON", expanded=False):
            st.json(metadata["plan"])

    if "insights" in metadata:
        with st.expander("💡 Insights JSON", expanded=False):
            st.json(metadata["insights"])

    if "chart_spec" in metadata:
        with st.expander("📊 Chart Spec", expanded=False):
            st.json(metadata["chart_spec"])

    if "model" in metadata:
        st.caption(f"🤖 Model: `{metadata['model']}`")

    if "row_count" in metadata:
        st.caption(f"📦 Rows returned: `{metadata['row_count']}`")
