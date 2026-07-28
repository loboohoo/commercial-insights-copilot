"""
Chat interface component.

Displays the conversation history and a text input for new questions.
Shows the analyst's narrative response and recommendations inline.
"""
from __future__ import annotations
import streamlit as st

# Built-in demo questions shown as clickable chips
DEMO_QUESTIONS = [
    "Who are the top 5 sales reps by revenue in Q4 2024?",
    "Which product category has the highest churn rate?",
    "Compare revenue growth across regions from 2023 to 2024.",
    "Which customer segment is most at risk of churn in the Midwest?",
    "Show monthly revenue trend for the SaaS category in 2024.",
]


def render_chat(data_mode: str) -> str | None:
    """
    Render the chat panel.

    Returns:
        The user's submitted question (str), or None if no new question.
    """
    # ── Conversation history ───────────────────────────────────────────────
    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"], avatar="🧑" if msg["role"] == "user" else "🤖"):
            if msg["role"] == "user":
                st.markdown(f"**{msg['content']}**")
            else:
                _render_assistant_message(msg["content"])

    # ── Demo question chips (only shown when chat is empty) ────────────────
    if not st.session_state.messages and data_mode == "builtin":
        st.markdown(
            "<p style='color:#64748B;font-size:13px;margin-bottom:6px;'>"
            "✨ Try a demo question:</p>",
            unsafe_allow_html=True,
        )
        cols = st.columns(2)
        for i, q in enumerate(DEMO_QUESTIONS[:4]):
            if cols[i % 2].button(
                q,
                key=f"demo_q_{i}",
                use_container_width=True,
                type="secondary",
            ):
                return q

    # ── Input box ──────────────────────────────────────────────────────────
    placeholder = (
        "Ask about your data… (e.g. 'Show top products by sales')"
        if data_mode == "upload"
        else "Ask a sales analytics question…"
    )
    user_input = st.chat_input(placeholder=placeholder)
    return user_input


def _render_assistant_message(content: dict) -> None:
    """Render a rich assistant response (narrative + recommendations)."""
    report = content.get("report", {})

    # Narrative
    narrative = report.get("narrative", "")
    if narrative:
        st.markdown(narrative)

    # Recommendations
    recommendation = report.get("recommendation", "")
    if recommendation:
        st.markdown("---")
        st.markdown("**💡 Recommendations**")
        st.markdown(recommendation)

    # Error state
    error = content.get("error")
    if error:
        st.error(f"⚠️ Pipeline error: {error}")

    # Metadata footer
    elapsed = content.get("elapsed_ms", 0)
    data_mode_label = "📁 Uploaded Data" if content.get("data_mode") == "upload" else "🏢 Built-in CRM"
    st.caption(f"{data_mode_label}  ·  ⏱ {elapsed:,}ms")


def add_user_message(question: str) -> None:
    """Append a user message to session history."""
    st.session_state.messages.append({"role": "user", "content": question})


def add_assistant_message(response_data: dict) -> None:
    """Append an assistant response to session history."""
    st.session_state.messages.append({"role": "assistant", "content": response_data})


def clear_chat() -> None:
    """Reset conversation history."""
    st.session_state.messages = []
