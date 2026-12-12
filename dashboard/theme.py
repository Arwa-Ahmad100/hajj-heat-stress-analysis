"""Visual identity of the dashboard: palette, page styles and the Plotly layout used by every chart.

The palette follows the project presentation: white background, green primary, orange and yellow accents,
dark green-grey text and light grey panels. Yellow is kept for highlights only, because it has low contrast
on white for lines and text.
"""

PRIMARY_GREEN = "#177245"
ORANGE = "#ED8B2C"
YELLOW = "#F4C542"
DARK_TEXT = "#202B26"
LIGHT_GRAY = "#F6F8F5"
MUTED_TEXT = "#5B6660"
BORDER = "#E3E8E2"
GRID = "#EEF2EE"
SLATE_BLUE = "#3B6E8F"

SITE_COLORS = {
    "Mina": PRIMARY_GREEN,
    "Muzdalifah": ORANGE,
    "Arafat": SLATE_BLUE,
}

FONT_FAMILY = "Inter, Segoe UI, system-ui, sans-serif"

CSS = f"""
<style>
    .stApp {{ background: #FFFFFF; color: {DARK_TEXT}; font-family: {FONT_FAMILY}; font-size: 1rem; }}
    section[data-testid="stSidebar"] {{ background: {LIGHT_GRAY}; }}
    .block-container {{ padding-top: 2rem; padding-bottom: 2rem; max-width: 1280px; }}
    .hx-title {{ font-size: 2rem; font-weight: 650; color: {DARK_TEXT}; margin: 0 0 0.25rem 0; }}
    .hx-purpose {{ font-size: 1.0625rem; color: {MUTED_TEXT}; margin-bottom: 1.25rem; }}
    .hx-section {{ font-size: 1.375rem; font-weight: 600; color: {DARK_TEXT}; margin: 1.5rem 0 0.25rem 0; }}
    .hx-section-note {{ font-size: 1rem; color: {MUTED_TEXT}; margin-bottom: 0.6rem; }}
    .hx-card {{
        background: #FFFFFF; border: 1px solid {BORDER}; border-radius: 12px;
        padding: 16px 18px; height: 100%; box-shadow: 0 1px 2px rgba(32, 43, 38, 0.04);
    }}
    .hx-card-accent {{ border-left: 4px solid {PRIMARY_GREEN}; }}
    .hx-card-orange {{ border-left: 4px solid {ORANGE}; }}
    .hx-label {{ font-size: 0.875rem; color: {MUTED_TEXT}; text-transform: uppercase; letter-spacing: 0.06em; }}
    .hx-value {{ font-size: 1.75rem; font-weight: 650; color: {DARK_TEXT}; line-height: 1.25; margin-top: 4px; }}
    .hx-detail {{ font-size: 0.9375rem; color: {MUTED_TEXT}; margin-top: 4px; }}
    .hx-panel {{
        background: {LIGHT_GRAY}; border-radius: 12px; padding: 14px 18px; border: 1px solid {BORDER};
    }}
    .hx-panel li {{ margin-bottom: 6px; }}
    .hx-flow {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: stretch; margin: 0.5rem 0 1rem 0; }}
    .hx-stage {{
        flex: 1 1 130px; background: #FFFFFF; border: 1px solid {BORDER}; border-top: 3px solid {PRIMARY_GREEN};
        border-radius: 10px; padding: 10px 12px; min-width: 130px;
    }}
    .hx-stage-name {{ font-weight: 600; font-size: 1rem; color: {DARK_TEXT}; }}
    .hx-stage-detail {{ font-size: 0.875rem; color: {MUTED_TEXT}; margin-top: 4px; }}
    .hx-arrow {{ align-self: center; color: {MUTED_TEXT}; font-size: 1.1rem; }}
</style>
"""


def apply_theme(st_module) -> None:
    """Inject the page styles once per run. Colours for widgets come from .streamlit/config.toml."""
    st_module.markdown(CSS, unsafe_allow_html=True)


def chart_layout(title: str, x_title: str, y_title: str) -> dict:
    """Plotly layout shared by every chart: title, axis titles with units, legend below the plot."""
    return dict(
        template="plotly_white",
        title=dict(text=title, x=0, xanchor="left", font=dict(size=16, color=DARK_TEXT)),
        font=dict(family=FONT_FAMILY, color=DARK_TEXT, size=13),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        margin=dict(l=60, r=24, t=64, b=56),
        legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="left", x=0),
        xaxis=dict(title=x_title, gridcolor=GRID, zeroline=False),
        yaxis=dict(title=y_title, gridcolor=GRID, zeroline=False),
        hoverlabel=dict(font=dict(family=FONT_FAMILY)),
    )
