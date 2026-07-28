"""
Plotly chart generator.

Converts (query_result rows + chart_spec from Report Agent) into a
Plotly figure serialised as JSON. The frontend deserialises this JSON
and renders it with st.plotly_chart().

Supported chart types:
  - bar          (vertical or horizontal)
  - line         (time series)
  - scatter      (two continuous metrics)
  - pie          (distribution)
  - heatmap      (cross-tab / matrix)

Falls back gracefully if the chart_spec is missing or invalid.
"""
from __future__ import annotations
from typing import Any
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# ── Colour palette (dark, premium feel) ──────────────────────────────────────
PALETTE = [
    "#6366F1",  # indigo
    "#22D3EE",  # cyan
    "#F59E0B",  # amber
    "#10B981",  # emerald
    "#F43F5E",  # rose
    "#A78BFA",  # violet
    "#34D399",  # green
    "#FB923C",  # orange
]

PLOTLY_TEMPLATE = "plotly_dark"


def _safe_df(rows: list[dict]) -> pd.DataFrame:
    """Convert query result rows to a DataFrame, coercing numeric types."""
    df = pd.DataFrame(rows)
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="ignore")
    return df


def generate_chart(
    rows: list[dict[str, Any]],
    chart_spec: dict[str, Any],
) -> dict | None:
    """
    Generate a Plotly figure from query results and a chart spec.

    Args:
        rows:       Raw query result rows (list of dicts from DuckDB).
        chart_spec: Dict with keys: chart_type, x_field, y_field, title,
                    orientation, color_field.

    Returns:
        Plotly figure as a JSON-serialisable dict, or None on failure.
    """
    if not rows or not chart_spec:
        return None

    try:
        return _dispatch(rows, chart_spec)
    except Exception as exc:
        print(f"[chart] Generation failed: {exc}. Falling back to table chart.")
        return _fallback_table(rows)


def _dispatch(rows: list[dict], spec: dict) -> dict | None:
    df           = _safe_df(rows)
    chart_type   = (spec.get("chart_type") or "bar").lower()
    x_field      = spec.get("x_field")
    y_field      = spec.get("y_field")
    title        = spec.get("title", "Query Results")
    orientation  = spec.get("orientation", "vertical")
    color_field  = spec.get("color_field")

    # Auto-detect fields if not specified
    if not x_field or x_field not in df.columns:
        x_field = df.columns[0] if len(df.columns) > 0 else None
    if not y_field or y_field not in df.columns:
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        y_field = numeric_cols[0] if numeric_cols else (df.columns[1] if len(df.columns) > 1 else None)

    if x_field is None or y_field is None:
        return _fallback_table(rows)

    if color_field and color_field not in df.columns:
        color_field = None

    if chart_type == "bar":
        return _bar(df, x_field, y_field, title, orientation, color_field)
    elif chart_type == "line":
        return _line(df, x_field, y_field, title, color_field)
    elif chart_type == "scatter":
        return _scatter(df, x_field, y_field, title, color_field)
    elif chart_type == "pie":
        return _pie(df, x_field, y_field, title)
    elif chart_type == "heatmap":
        return _heatmap(df, x_field, y_field, title)
    else:
        return _bar(df, x_field, y_field, title, orientation, color_field)


def _apply_layout(fig: go.Figure, title: str) -> go.Figure:
    """Apply consistent dark-theme layout to any figure."""
    fig.update_layout(
        title=dict(text=title, font=dict(size=18, color="#E2E8F0")),
        template=PLOTLY_TEMPLATE,
        paper_bgcolor="#1E293B",
        plot_bgcolor="#1E293B",
        font=dict(family="Inter, sans-serif", color="#CBD5E1"),
        margin=dict(l=40, r=40, t=60, b=40),
        colorway=PALETTE,
        legend=dict(bgcolor="rgba(0,0,0,0)", bordercolor="rgba(255,255,255,0.1)"),
    )
    return fig


def _bar(df, x, y, title, orientation, color) -> dict:
    kwargs = dict(data_frame=df, x=x, y=y, title=title, color_discrete_sequence=PALETTE)
    if color:
        kwargs["color"] = color
    if orientation == "horizontal":
        kwargs["x"], kwargs["y"] = y, x
        kwargs["orientation"] = "h"
    fig = px.bar(**kwargs)
    _apply_layout(fig, title)
    return json.loads(fig.to_json())


def _line(df, x, y, title, color) -> dict:
    kwargs = dict(data_frame=df, x=x, y=y, title=title, color_discrete_sequence=PALETTE)
    if color:
        kwargs["color"] = color
    fig = px.line(**kwargs, markers=True)
    fig.update_traces(line=dict(width=2.5))
    _apply_layout(fig, title)
    return json.loads(fig.to_json())


def _scatter(df, x, y, title, color) -> dict:
    kwargs = dict(data_frame=df, x=x, y=y, title=title, color_discrete_sequence=PALETTE)
    if color:
        kwargs["color"] = color
    fig = px.scatter(**kwargs, size_max=20)
    _apply_layout(fig, title)
    return json.loads(fig.to_json())


def _pie(df, names_col, values_col, title) -> dict:
    fig = px.pie(
        df,
        names=names_col,
        values=values_col,
        title=title,
        color_discrete_sequence=PALETTE,
        hole=0.35,  # donut style
    )
    _apply_layout(fig, title)
    return json.loads(fig.to_json())


def _heatmap(df, x, y, title) -> dict:
    # Pivot for heatmap if possible
    try:
        pivot = df.pivot(columns=x, values=y)
        fig   = px.imshow(pivot, title=title, color_continuous_scale="Viridis")
    except Exception:
        fig = px.density_heatmap(df, x=x, y=y, title=title)
    _apply_layout(fig, title)
    return json.loads(fig.to_json())


def _fallback_table(rows: list[dict]) -> dict:
    """Return a Plotly Table when chart generation is not possible."""
    if not rows:
        return None
    cols  = list(rows[0].keys())
    vals  = [[str(r.get(c, "")) for r in rows] for c in cols]
    fig   = go.Figure(go.Table(
        header=dict(
            values=[f"<b>{c}</b>" for c in cols],
            fill_color="#1E293B",
            font=dict(color="#6366F1", size=13),
            align="left",
        ),
        cells=dict(
            values=vals,
            fill_color="#0F172A",
            font=dict(color="#CBD5E1", size=12),
            align="left",
        ),
    ))
    _apply_layout(fig, "Query Results")
    return json.loads(fig.to_json())
