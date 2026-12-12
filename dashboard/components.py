"""Reusable Streamlit building blocks: page header, stat cards, notes and chart display.

All text put into HTML is escaped first, so values from the database cannot inject markup.
"""

import html

import streamlit as st


def _esc(text) -> str:
    return html.escape("" if text is None else str(text))


def page_header(title: str, purpose: str) -> None:
    st.markdown(
        f'<div class="hx-title">{_esc(title)}</div>'
        f'<div class="hx-purpose">{_esc(purpose)}</div>',
        unsafe_allow_html=True,
    )


def section(title: str, note: str = "") -> None:
    st.markdown(f'<div class="hx-section">{_esc(title)}</div>', unsafe_allow_html=True)
    if note:
        st.markdown(f'<div class="hx-section-note">{_esc(note)}</div>', unsafe_allow_html=True)


def stat_card(label: str, value: str, detail: str = "", accent: str = "accent") -> None:
    """One value with a label. Use sparingly: a page should show only the facts it needs."""
    css = "hx-card-accent" if accent == "accent" else "hx-card-orange"
    detail_html = f'<div class="hx-detail">{_esc(detail)}</div>' if detail else ""
    st.markdown(
        f'<div class="hx-card {css}">'
        f'<div class="hx-label">{_esc(label)}</div>'
        f'<div class="hx-value">{_esc(value)}</div>'
        f"{detail_html}</div>",
        unsafe_allow_html=True,
    )


def panel(items) -> None:
    """A light grey panel with a bullet list of plain sentences."""
    body = "".join(f"<li>{_esc(item)}</li>" for item in items)
    st.markdown(f'<div class="hx-panel"><ul style="margin:0;padding-left:18px">{body}</ul></div>',
                unsafe_allow_html=True)


def note(text: str) -> None:
    st.caption(text)


def not_available(label: str, reason: str) -> None:
    stat_card(label, "Not available", reason, accent="orange")


def database_error(error_type: str) -> None:
    st.error(
        "PostgreSQL could not be read. Check that the database is running and that DATABASE_URL is set "
        f"(error type: {error_type}). The database address and password are never shown here."
    )


def show_chart(fig) -> None:
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def flow(stages) -> None:
    """Pipeline stages as a row of cards joined by arrows. Each stage is (name, detail)."""
    parts = []
    for index, (name, detail) in enumerate(stages):
        if index:
            parts.append('<div class="hx-arrow">&rarr;</div>')
        parts.append(
            f'<div class="hx-stage"><div class="hx-stage-name">{_esc(name)}</div>'
            f'<div class="hx-stage-detail">{_esc(detail)}</div></div>'
        )
    st.markdown(f'<div class="hx-flow">{"".join(parts)}</div>', unsafe_allow_html=True)
